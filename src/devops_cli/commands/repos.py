"""Repos command group: clone-org, clone, list, update."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Final

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future

    from devops_cli.github.client import GitHubClient
    from devops_cli.github.onboard.model import OnboardOptions

import typer

from devops_cli.commands.workspace import sync_from_repos
from devops_cli.config.constants import (
    CONST_BRANCH_TYPES,
    CONST_GITHUB_HOST,
    CONST_GITHUB_REPO_SUFFIX,
    CONST_OUTPUT_FORMAT_TABLE,
    CONST_URL_SCHEME_HTTPS,
)
from devops_cli.config.settings import load_settings
from devops_cli.core import clock
from devops_cli.core.cli import VerdictExit, new_typer, repo_label
from devops_cli.core.paths import validate_no_path_traversal
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import is_dry_run
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
from devops_cli.exceptions import DevOpsCLIError, GitOperationError
from devops_cli.git.branch_form import is_valid_slug, slug_from_title
from devops_cli.git.git_plans import (
    plan_clone,
    plan_clone_org,
    plan_reload_workspace,
    plan_repo_sync,
    reload_workspace_argv,
)
from devops_cli.git.operations import (
    clone_repo,
    current_branch,
    fetch_all_remotes,
    gone_upstream_branch,
    iter_workspace_repos,
    parse_clone_destination,
    pull_tracking,
)
from devops_cli.git.worktree_add import (
    PreReadOrigin,
    ReclaimResult,
    WorktreeAddReport,
    add_worktree,
    managed_folder,
    read_remote_heads,
    reclaim_merged_worktrees,
)
from devops_cli.git.worktree_inventory import inventory_worktrees, plan_prune, prune_worktrees
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    format_bytes,
    format_duration,
    print_error,
    print_info,
    print_success,
    print_table,
    print_warning,
    track_progress,
    write_stdout,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.roadmap.claim import claim_as_agent, claim_request_lines, progress_as_agent
from devops_cli.roadmap.commit_title import commit_type
from devops_cli.security.sanitizer import mask_secrets
from devops_cli.telemetry import ContextPropagatingThreadPoolExecutor, trace_span

app = new_typer(help=HELP.repos.app, no_args_is_help=True)


# =============================================================================
# Repos & Workspace Synchronization Helpers
# =============================================================================


def _github_https_url(full_name: str) -> str:
    return f"{CONST_URL_SCHEME_HTTPS}{CONST_GITHUB_HOST}/{full_name}{CONST_GITHUB_REPO_SUFFIX}"


def _require_client() -> GitHubClient:
    """The session's client, exiting with the unauthenticated error when gh has no token."""
    from devops_cli.github.session import get_github_session

    session = get_github_session()
    return session.client


def _current_branch(repo_dir: Path) -> str:
    try:
        return current_branch(repo_dir) or "HEAD detached"
    except GitOperationError:
        return "unknown"


def _reload_workspace(workspace_file: Path) -> None:
    from devops_cli.config.defaults import DEFAULT_SUBPROCESS_TIMEOUT_SECONDS

    try:
        run_subprocess(
            reload_workspace_argv(workspace_file),
            check=False,
            timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        )
    except OSError, subprocess.SubprocessError:
        from devops_cli.lang import MESSAGES

        print_warning(MESSAGES.messages.vscode_cli_unavailable, prefix=False)


def _sync_and_reload_workspace(root: Path, ws_file: Path) -> None:
    sync_from_repos(root, ws_file)
    _reload_workspace(ws_file)


def _resolve_safe_org_dir(root: Path, org_name: str) -> Path:
    """Validate organization name against path traversal and return resolved directory."""
    try:
        validate_no_path_traversal(org_name, label="Organization name")
    except Exception as exc:
        print_error(f"Invalid organization name: {exc}", prefix=False)
        raise typer.Exit(1) from exc

    org_dir = (root / org_name).resolve()
    if not org_dir.is_relative_to(root):
        print_error("Invalid destination path: path traversal not allowed.", prefix=False)
        raise typer.Exit(1)
    return org_dir


def _ensure_gitea_remote_for_clone(repo_dir: Path, base_dir: Path, settings: Any) -> None:
    if not settings.gitea.url:
        return
    from devops_cli.config.settings import get_gitea_token
    from devops_cli.gitea.client import GiteaClient
    from devops_cli.gitea.exceptions import GiteaAccessBlocked, GiteaError
    from devops_cli.gitea.remotes import ensure_clone_remotes, seed_failure_message

    token = get_gitea_token(settings)
    if not token:
        print_warning(
            f"Gitea remote setup skipped for {repo_dir.name}: gitea.token is not set. Run 'devops config set gitea.token'.",
            prefix=False,
        )
        return
    try:
        with GiteaClient(settings.gitea.url, token) as client:
            result = ensure_clone_remotes(repo_dir, base_dir, client, settings, dry_run=False)
        if result.seed.state == "failed":
            # The message holds git output. Text in square brackets is no Rich markup.
            print_warning(seed_failure_message(repo_dir.name, result.seed), prefix=False, safe=True)
    except (GiteaError, GiteaAccessBlocked, subprocess.SubprocessError, OSError) as exc:
        print_warning(
            f"Gitea remote setup for {repo_dir.name} failed: {exc}",
            prefix=False,
        )


def _clone_single_org_repo(repo: Any, org_dir: Path, root: Path, settings: Any) -> None:
    """Clone a single repository within the validated organization directory."""
    try:
        validate_no_path_traversal(repo.name, label="Repository name")
    except Exception:  # noqa: BLE001
        print_error(f"skip {repo.name} (path traversal detected)")
        return
    dest = (org_dir / repo.name).resolve()
    if not dest.is_relative_to(org_dir):
        print_error(f"skip {repo.name} (path traversal detected)")
        return
    if dest.exists():
        print_warning(f"skip {repo.name} (already exists)")
        return
    try:
        clone_repo(_github_https_url(repo.full_name), dest)
        _ensure_gitea_remote_for_clone(dest, root, settings)
        print_success(f"done {repo.name}")
    except (OSError, subprocess.SubprocessError, Exception) as exc:  # noqa: BLE001
        print_error(f"fail {repo.name}: {mask_secrets(str(exc))}")


# =============================================================================
# Command: devops repos clone-org
# =============================================================================


@app.command("clone-org")
@dry_run_class("request-plan")
def clone_org(
    org: Annotated[
        str | None,
        typer.Argument(help=HELP.repos.org_name, show_default=False),
    ] = None,
    base_dir: Annotated[
        Path | None, typer.Option("--base-dir", "-d", help=HELP.options.base_dir)
    ] = None,
    private: Annotated[bool, typer.Option("--private/--no-private")] = True,
    forks: Annotated[bool, typer.Option("--forks/--no-forks")] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Clone all repos from a GitHub org into `repos/<org>/.`."""
    settings = load_settings()
    org_name = org or settings.github.default_org
    if not org_name:
        print_error(MESSAGES.repos.no_org_configured, prefix=False)
        raise typer.Exit(1)

    root = (base_dir or settings.repos.base_dir).resolve()
    org_dir = _resolve_safe_org_dir(root, org_name)
    if dry_run or is_dry_run():
        render_request_plan(
            MESSAGES.repos.clone_org_dry_run_heading,
            plan_clone_org(org_name, org_dir, settings.workspace.file, include_private=private),
            [MESSAGES.repos.workspace_dry_run_note.format(path=settings.workspace.file)],
        )
        return
    client = _require_client()

    repos = client.get_org_repos(
        org_name,
        include_private=private,
        include_forks=forks,
        include_archived=False,
    )
    org_dir.mkdir(parents=True, exist_ok=True)

    print_info(
        MESSAGES.repos.cloning_org_repos.format(count=len(repos), dest=org_dir), prefix=False
    )
    for repo in track_progress(repos, description="Cloning..."):
        _clone_single_org_repo(repo, org_dir, root, settings)

    _sync_and_reload_workspace(root, settings.workspace.file)


# =============================================================================
# Command: devops repos clone
# =============================================================================


@app.command()
@dry_run_class("request-plan")
def clone(
    url: Annotated[str, typer.Argument(help=HELP.repos.repo_url)],
    base_dir: Annotated[
        Path | None, typer.Option("--base-dir", "-d", help=HELP.options.base_dir)
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Clone an individual repository into `repos/<org>/<name>/.` (or `repos/_standalone/<name>/.`)."""
    if url.startswith("-"):
        print_error(MESSAGES.repos.invalid_url_hyphen, prefix=False)
        raise typer.Exit(1)

    settings = load_settings()
    root = (base_dir or settings.repos.base_dir).resolve()
    try:
        org_name, raw_name = parse_clone_destination(url)
        validate_no_path_traversal(org_name, label="Organization name")
        validate_no_path_traversal(raw_name, label="Repository name")
    except Exception as exc:
        print_error(MESSAGES.repos.invalid_dest_path, prefix=False)
        raise typer.Exit(1) from exc

    dest_dir = (root / org_name).resolve()
    dest = (dest_dir / raw_name).resolve()
    if (
        not dest.is_relative_to(root)
        or not dest.is_relative_to(dest_dir)
        or org_name in (".", "..")
        or raw_name in (".", "..")
    ):
        print_error(MESSAGES.repos.invalid_dest_path, prefix=False)
        raise typer.Exit(1)

    if dest.exists():
        print_warning(MESSAGES.repos.already_exists.format(dest=dest), prefix=False)
        raise typer.Exit(1)

    if dry_run or is_dry_run():
        render_request_plan(
            MESSAGES.repos.clone_dry_run_heading,
            plan_clone(mask_secrets(url), dest, settings.workspace.file),
            [MESSAGES.repos.workspace_dry_run_note.format(path=settings.workspace.file)],
        )
        return

    dest_dir.mkdir(parents=True, exist_ok=True)
    masked_url = mask_secrets(url)
    print_info(MESSAGES.repos.cloning_repo.format(url=masked_url, dest=dest), prefix=False)
    clone_repo(url, dest)
    _ensure_gitea_remote_for_clone(dest, root, settings)
    _sync_and_reload_workspace(root, settings.workspace.file)
    print_success(MESSAGES.repos.done, prefix=False)


# =============================================================================
# Command: devops repos list
# =============================================================================


@app.command("list")
@dry_run_class("no-external-request")
def list_repos(
    base_dir: Annotated[Path | None, typer.Option("--base-dir", "-d")] = None,
) -> None:
    """List all cloned repositories."""
    settings = load_settings()
    root = base_dir or settings.repos.base_dir

    if not root.exists():
        print_warning(MESSAGES.repos.repos_dir_not_found.format(root=root), prefix=False)
        raise typer.Exit(0)

    rows = [
        [repo_dir.parent.name, repo_dir.name, _current_branch(repo_dir)]
        for repo_dir in iter_workspace_repos(root)
    ]

    print_table(
        title=MESSAGES.repos.table_title_cloned.format(root=root),
        columns=[("Org / Group", "accent"), "Repository", ("Branch", "status.ok")],
        rows=rows,
    )


# =============================================================================
# Command: devops repos sync / update
# =============================================================================


_SYNC_MAX_WORKERS: Final[int] = 4


@dataclass(frozen=True)
class _RepoSyncResult:
    label: str
    ok: bool
    messages: tuple[tuple[str, str, bool], ...]
    fetch_seconds: float
    pull_seconds: float
    push_seconds: float
    total_seconds: float


def _emit_sync_message(kind: str, text: str, *, prefix: bool) -> None:
    if kind == "success":
        print_success(text, prefix=prefix)
    elif kind == "warning":
        print_warning(text, prefix=prefix)
    elif kind == "error":
        print_error(text, prefix=prefix)
    else:
        print_info(text, prefix=prefix)


def _format_sync_timing(res: _RepoSyncResult) -> str:
    return (
        f"{format_duration(res.total_seconds)} "
        f"(fetch={format_duration(res.fetch_seconds)}, "
        f"pull={format_duration(res.pull_seconds)}, "
        f"push={format_duration(res.push_seconds)})"
    )


def _print_sync_results(
    results: list[_RepoSyncResult], *, verbose: bool, run_seconds: float
) -> None:
    for res in results:
        timing = _format_sync_timing(res) if verbose else ""
        timing_printed = False
        for kind, text, prefix in res.messages:
            if verbose and not timing_printed and kind == "success" and text == res.label:
                print_success(f"{res.label}: {timing}", prefix=prefix)
                timing_printed = True
            else:
                _emit_sync_message(kind, text, prefix=prefix)
        if verbose and not timing_printed:
            print_info(f"{res.label}: {timing}", prefix=False)
    if verbose:
        print_info(f"Total: {format_duration(run_seconds)}", prefix=False)


def _pull_synced_repo(
    repo_dir: Path,
    label: str,
    *,
    pull: bool,
    failed: bool,
    messages: list[tuple[str, str, bool]],
) -> bool:
    try:
        gone_branch = gone_upstream_branch(repo_dir) if pull else None
        if gone_branch is not None:
            messages.append(
                (
                    "warning",
                    f"{label} ({gone_branch}): on a branch whose remote is gone; skipping pull.",
                    True,
                )
            )
            return failed
        if pull:
            pull_tracking(repo_dir)
        if not failed:
            messages.append(("success", label, True))
    except (DevOpsCLIError, OSError, subprocess.SubprocessError) as exc:
        messages.append(("error", f"{label}: {exc}", True))
        return True
    return failed


def _sync_single_repo(
    repo_dir: Path,
    label: str,
    settings: Any,
    *,
    pull: bool,
    no_gitea: bool,
) -> _RepoSyncResult:
    clone_start = clock.monotonic()
    messages: list[tuple[str, str, bool]] = []
    failed = False
    fetch_errors: dict[str, GitOperationError] = {}

    fetch_start = clock.monotonic()
    try:
        fetch_errors = fetch_all_remotes(repo_dir)
    except (DevOpsCLIError, OSError, subprocess.SubprocessError) as exc:
        fetch_seconds = clock.monotonic() - fetch_start
        messages.append(("error", f"{label}: {exc}", True))
        return _RepoSyncResult(
            label=label,
            ok=False,
            messages=tuple(messages),
            fetch_seconds=fetch_seconds,
            pull_seconds=0.0,
            push_seconds=0.0,
            total_seconds=clock.monotonic() - clone_start,
        )
    fetch_seconds = clock.monotonic() - fetch_start

    for remote, fetch_exc in fetch_errors.items():
        failed = True
        messages.append(("error", f"{label} ({remote}): {fetch_exc}", True))

    origin_failed = "origin" in fetch_errors

    pull_seconds = 0.0
    if not origin_failed:
        pull_start = clock.monotonic()
        failed = _pull_synced_repo(repo_dir, label, pull=pull, failed=failed, messages=messages)
        pull_seconds = clock.monotonic() - pull_start

    push_seconds = 0.0
    if not no_gitea and settings.gitea.url and not origin_failed:
        from devops_cli.gitea.remotes import sync_repo_to_gitea

        push_start = clock.monotonic()
        try:
            if not sync_repo_to_gitea(repo_dir, label, settings, messages=messages):
                failed = True
        except (DevOpsCLIError, OSError, subprocess.SubprocessError) as exc:
            failed = True
            messages.append(("error", f"{label}: Gitea push failed: {exc}", True))
        push_seconds = clock.monotonic() - push_start

    return _RepoSyncResult(
        label=label,
        ok=not failed,
        messages=tuple(messages),
        fetch_seconds=fetch_seconds,
        pull_seconds=pull_seconds,
        push_seconds=push_seconds,
        total_seconds=clock.monotonic() - clone_start,
    )


@app.command("sync")
@app.command()
@dry_run_class("request-plan")
def update(
    base_dir: Annotated[Path | None, typer.Option("--base-dir", "-d")] = None,
    pull: Annotated[bool, typer.Option("--pull/--no-pull")] = True,
    no_gitea: Annotated[
        bool,
        typer.Option("--no-gitea", help=HELP.repos.sync_no_gitea),
    ] = False,
    verbose: Annotated[
        bool,
        typer.Option("--verbose", help=HELP.repos.sync_verbose),
    ] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Fetch (and optionally pull) all tracking branches across repos, and push default branches to Gitea.

    GitHub owns the default branch. devops repos sync carries the default branch from origin
    to Gitea without force. Pass --no-gitea to skip pushing to Gitea. When a clone's checked-out
    branch tracks a remote branch that is gone, the sync skips the pull, reports the clone and
    branch as on a branch whose remote is gone, and leaves the checkout and local branch intact.
    """
    settings = load_settings()
    root = (base_dir or settings.repos.base_dir).resolve()

    repos_list = list(iter_workspace_repos(root))
    for ep_str in settings.gitea.extra_checkouts:
        ep = Path(ep_str).resolve()
        if ep.is_dir() and ep not in repos_list and (ep / ".git").exists():
            repos_list.append(ep)

    if not repos_list:
        print_warning(MESSAGES.repos.no_repos_found, prefix=False)
        raise typer.Exit(0)

    if dry_run or is_dry_run():
        _plan_update(repos_list, settings.workspace.file, pull=pull)
        return

    run_start = clock.monotonic()
    worker_count = min(_SYNC_MAX_WORKERS, len(repos_list))
    with ContextPropagatingThreadPoolExecutor(max_workers=worker_count) as pool:
        futures: list[Future[_RepoSyncResult]] = [
            pool.submit(
                _sync_single_repo,
                repo_dir,
                repo_label(repo_dir),
                settings,
                pull=pull,
                no_gitea=no_gitea,
            )
            for repo_dir in repos_list
        ]
        results = [future.result() for future in track_progress(futures, description="Updating...")]
    run_elapsed = clock.monotonic() - run_start
    _print_sync_results(results, verbose=verbose, run_seconds=run_elapsed)

    _sync_and_reload_workspace(root, settings.workspace.file)
    if any(not res.ok for res in results):
        raise typer.Exit(1)


def _plan_update(repos_list: list[Path], ws_file: Path, *, pull: bool) -> None:
    """Print the fetches, pulls and the workspace reload of `repos sync`, and make none. A
    repository whose plan fails is reported as the run reports it, and the exit status is 1."""
    requests: list[PlannedRequest] = []
    failed = False
    for repo_dir in repos_list:
        label = repo_label(repo_dir)
        try:
            requests.extend(plan_repo_sync(repo_dir, label, pull=pull))
        except (DevOpsCLIError, OSError, ValueError) as exc:
            failed = True
            print_error(f"{label}: {exc}")
    requests.extend(plan_reload_workspace(ws_file))
    render_request_plan(
        MESSAGES.repos.sync_dry_run_heading,
        requests,
        [MESSAGES.repos.workspace_dry_run_note.format(path=ws_file)],
    )
    if failed:
        raise typer.Exit(1)


# =============================================================================
# Command: devops repos remotes
# =============================================================================


@app.command("remotes")
@dry_run_class("request-plan")
def remotes(
    base_dir: Annotated[
        Path | None, typer.Option("--base-dir", "-d", help=HELP.repos.remotes_base_dir)
    ] = None,
    path: Annotated[
        list[Path] | None, typer.Option("--path", "-p", help=HELP.repos.remotes_path)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Ensure Gitea remotes, organizations, repositories, protections, and default branch seeds.

    GitHub owns the default branch (main), tags, pull requests, CI, and releases. Gitea owns
    iteration branches.

    Setup:
    1. Set the keyring token: devops config set gitea.token
       The token needs the scopes write:repository, write:organization and write:user.
    2. Connect to Gitea: devops repos gitea connect
    3. Configure remotes: devops repos remotes

    You can run the command again: a second run changes nothing. When a seed push fails, the
    table shows "failed", the command prints the last lines of the git output and exits 1. The
    hooks of the clone run on that push, as on any push.

    Traffic passes Cloudflare Access through the homelab-public-ip-bypass policy.
    Push iteration branches to Gitea with: git push -u gitea <topic>
    """
    from devops_cli.gitea.remotes import run_repos_remotes

    run_repos_remotes(base_dir, path, dry_run=dry_run or is_dry_run())


# =============================================================================
# Subcommand Group: devops repos worktrees
# =============================================================================

worktrees_app = new_typer(help=HELP.repos.worktrees_app, no_args_is_help=True)
app.add_typer(worktrees_app, name="worktrees")

# =============================================================================
# Subcommand Group: devops repos gitea
# =============================================================================

gitea_app = new_typer(help=HELP.repos.gitea_app, no_args_is_help=True)
app.add_typer(gitea_app, name="gitea")

credential_app = new_typer(help=HELP.repos.gitea_credential_app, hidden=True)
gitea_app.add_typer(credential_app, name="credential", hidden=True)


@gitea_app.command("connect")
@dry_run_class("request-plan")
def gitea_connect(
    url: Annotated[str | None, typer.Option("--url", help=HELP.repos.gitea_connect_url)] = None,
    context: Annotated[
        str | None, typer.Option("--context", help=HELP.repos.gitea_connect_context)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Connect devops-cli to Gitea, verify credentials, and store settings."""
    from devops_cli.commands.k8s.networking import (
        _discover_ingress_hosts,
        _find_service_ingress_url,
    )
    from devops_cli.config.settings import (
        _validate_gitea_url,
        dotted_set,
        get_gitea_token,
        save_settings,
    )
    from devops_cli.dry_run import is_dry_run
    from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
    from devops_cli.gitea.client import GiteaClient
    from devops_cli.gitea.exceptions import GiteaAccessBlocked, GiteaError

    if dry_run or is_dry_run():
        target = url or "http://gitea-http.gitea.svc.cluster.local:3000"
        plan = [
            PlannedRequest("GET", f"{target}/api/v1/version"),
            PlannedRequest("GET", f"{target}/api/v1/user"),
        ]
        render_request_plan("devops repos gitea connect", plan)
        return

    effective_url: str | None = url
    if effective_url is not None:
        try:
            effective_url = _validate_gitea_url(effective_url)
        except ValueError as exc:
            print_error(f"Invalid Gitea URL: {exc}", prefix=False)
            raise typer.Exit(1) from exc
    else:
        ingress_map = _discover_ingress_hosts(effective_ctx=context)
        discovered = _find_service_ingress_url("gitea-http", ingress_map, namespace="gitea")
        if not discovered:
            print_error(
                "No Ingress or HTTPRoute found for Gitea service 'gitea-http'. Pass --url.",
                prefix=False,
            )
            raise typer.Exit(1)
        try:
            effective_url = _validate_gitea_url(discovered)
        except ValueError as exc:
            print_error(f"Discovered Gitea Ingress URL is invalid: {exc}", prefix=False)
            raise typer.Exit(1) from exc

    settings = load_settings()
    token = get_gitea_token(settings)
    if not token:
        print_error(
            "Gitea token is not set. Run 'devops config set gitea.token' to set it.", prefix=False
        )
        raise typer.Exit(1)

    try:
        with GiteaClient(effective_url, token) as client:
            ver = client.version()
            user = client.current_user()
    except GiteaAccessBlocked as exc:
        print_error(str(exc), prefix=False)
        raise typer.Exit(1) from exc
    except GiteaError as exc:
        print_error(f"Gitea connection failed: {exc}", prefix=False)
        raise typer.Exit(1) from exc

    old_url = settings.gitea.url
    url_changed = old_url != effective_url
    dotted_set(settings, "gitea.url", effective_url)
    dotted_set(settings, "gitea.username", user.login)
    save_settings(settings, keys=("gitea.url", "gitea.username"))

    print_success(f"Connected to Gitea at {effective_url}", prefix=False)
    print_info(f"User: {user.login}", prefix=False)
    print_info(f"Version: {ver.version}", prefix=False)

    if url_changed and old_url is not None:
        print_warning(
            "Gitea URL changed. Run 'devops repos remotes' to update remotes.", prefix=False
        )


@credential_app.command("get")
@dry_run_class("no-external-request")
def credential_get() -> None:
    """Git credential helper get command."""
    import sys

    import httpx2

    from devops_cli.config.settings import get_gitea_token

    content = sys.stdin.read()
    data: dict[str, str] = {}
    for line in content.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip()

    protocol = data.get("protocol")
    host = data.get("host")
    if protocol != "https" or not host:
        return

    settings = load_settings()
    if not settings.gitea.url:
        return

    try:
        gitea_host = httpx2.URL(settings.gitea.url).host
    except ValueError, httpx2.InvalidURL:
        return

    from urllib.parse import urlsplit

    stdin_host = urlsplit(f"//{host}").hostname
    if stdin_host == gitea_host:
        token = get_gitea_token(settings)
        username = settings.gitea.username or ""
        if token:
            sys.stdout.write(f"username={username}\npassword={token}\n")
            sys.stdout.flush()


@credential_app.command("store")
@dry_run_class("no-external-request")
def credential_store() -> None:
    """Git credential helper store command (no-op)."""
    pass


@credential_app.command("erase")
@dry_run_class("no-external-request")
def credential_erase() -> None:
    """Git credential helper erase command (no-op)."""
    pass


def _format_worktree_table_row(entry: Any) -> list[str]:
    """Format single worktree entry for tabular display."""
    branch = entry.branch or "(detached)"
    dirty = "?" if entry.dirty is None else str(entry.dirty)
    locked = (
        f"locked=true ({entry.lock_reason})"
        if (entry.locked and entry.lock_reason)
        else ("locked=true" if entry.locked else "locked=false")
    )
    prunable = (
        f"prunable=true ({entry.prunable_reason})"
        if (entry.prunable and entry.prunable_reason)
        else ("prunable=true" if entry.prunable else "prunable=false")
    )
    issue = "" if entry.issue is None else str(entry.issue)
    return [entry.path, branch, issue, str(entry.ahead), dirty, locked, prunable]


@worktrees_app.command("status")
@dry_run_class("no-external-request")
def worktrees_status(
    repo_dir: Annotated[
        Path | None,
        typer.Option("--repo-dir", "-r", help=HELP.repos.worktrees_repo_dir),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.repos.worktrees_json),
    ] = False,
) -> None:
    """List every worktree with commits ahead of main, dirty-path count, and flags."""
    root = (repo_dir or find_repo_root()).resolve()
    entries = inventory_worktrees(root)

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        payload = [e.model_dump() for e in entries]
        emit_serialized(payload, resolved)
        return

    rows = [_format_worktree_table_row(e) for e in entries]
    print_table(
        title="Git Worktrees",
        columns=[
            ("Worktree", "accent"),
            ("Branch", "status.ok"),
            ("Issue", "accent"),
            ("Ahead", "accent"),
            ("Dirty", "status.warn"),
            ("Locked", "status.error"),
            ("Prunable", "muted"),
        ],
        rows=rows,
    )


def _render_prune_item(item: Any) -> None:
    """Render a single prune outcome message."""
    size = "" if item.size_bytes is None else format_bytes(item.size_bytes)
    if item.status == "removed":
        print_success(f"removed {item.path}" + (f" ({size})" if size else ""), prefix=False)
    elif item.status in {"would remove", "would check"}:
        detail = ", ".join(part for part in (item.reason, size) if part)
        print_info(f"{item.status} {item.path} ({detail})", prefix=False)
    elif item.status == "refused":
        print_warning(f"refused {item.path}: {item.reason}", prefix=False)
    elif item.status == "kept":
        print_info(
            MESSAGES.repos.worktrees_add_kept_line.format(path=item.path, reason=item.reason),
            prefix=False,
        )
    else:
        print_error(f"failed to remove {item.path}: {item.reason}", prefix=False)


def _render_prune_report(report: Any, *, dry_run: bool, confirm: bool) -> None:
    """Print a prune report as the table output of the command."""
    from devops_cli.dry_run.requests import PlannedRequest, render_request_plan

    for item in report.items:
        _render_prune_item(item)
    if dry_run:
        plan: list[PlannedRequest] = []
        for line in report.requests:
            method, _, target = line.partition(" ")
            plan.append(PlannedRequest(method, target))
        render_request_plan(
            MESSAGES.repos.worktrees_prune_heading,
            plan,
            MESSAGES.repos.worktrees_prune_dry_run_notes,
        )
    elif confirm:
        print_info(
            MESSAGES.repos.worktrees_prune_done.format(
                removed=report.removed_count,
                refused=report.refused_count,
                failed=report.failed_count,
                size=format_bytes(report.total_bytes),
            ),
            prefix=False,
        )
    else:
        would_remove = len([i for i in report.items if i.status == "would remove"])
        print_info(
            MESSAGES.repos.worktrees_prune_preview.format(
                would_remove=would_remove,
                refused=report.refused_count,
                size=format_bytes(report.total_bytes),
            ),
            prefix=False,
        )


def _claimed(report: WorktreeAddReport, *, origin: str | None, dry_run: bool) -> WorktreeAddReport:
    """The report with the claim of the issue for an agent (#2910): the claim runs after the
    worktree exists and never stops the command. A claim that is made sets the Status In Progress
    when the Status moves forward (#4685). A dry run lists the requests of the claim and makes
    none. An origin that is no GitHub repository has no roadmap to claim on."""
    if origin is None:
        return report
    if dry_run:
        lines = claim_request_lines(origin, report.issue)
        return report.model_copy(update={"requests": [*report.requests, *lines]})
    error = claim_as_agent(origin, report.issue)
    status_error = None if error else progress_as_agent(origin, report.issue)
    return report.model_copy(
        update={"claimed": error is None, "claim_error": error, "status_error": status_error}
    )


def _render_claim(report: WorktreeAddReport) -> None:
    """Print the claim of the issue after the worktree: a warning when it was not made."""
    if report.claim_error:
        print_warning(
            MESSAGES.repos.worktrees_add_not_claimed.format(
                issue=report.issue, reason=report.claim_error
            ),
            prefix=False,
        )
    elif report.claimed:
        print_info(MESSAGES.repos.worktrees_add_claimed.format(issue=report.issue), prefix=False)
    if report.status_error:
        print_warning(
            MESSAGES.repos.worktrees_add_status_not_set.format(
                issue=report.issue, reason=report.status_error
            ),
            prefix=False,
        )


def _render_add_report(report: Any) -> None:
    """Print what `add` did, or the commands that its dry run lists."""
    from devops_cli.dry_run.requests import PlannedRequest, render_request_plan

    if report.reclaim_error:
        print_warning(
            MESSAGES.repos.worktrees_add_not_reclaimed.format(reason=report.reclaim_error),
            prefix=False,
        )
    if report.status == "took over":
        print_success(
            MESSAGES.repos.worktrees_add_took_over.format(
                path=report.path, branch=report.branch, commits=report.commits
            ),
            prefix=False,
        )
        return
    if report.status == "created":
        print_success(
            MESSAGES.repos.worktrees_add_created.format(path=report.path, branch=report.branch),
            prefix=False,
        )
        return
    plan = [PlannedRequest(*line.partition(" ")[::2]) for line in report.requests]
    render_request_plan(
        MESSAGES.repos.worktrees_add_heading, plan, MESSAGES.repos.worktrees_add_dry_run_notes
    )


def _resolve_branch_from_title(
    title: str, branch_type: str | None, slug: str | None
) -> tuple[str, str]:
    derived_type = commit_type(title)
    if derived_type is None:
        raise typer.BadParameter(
            f"Title {title!r} has no Conventional Commit type.",
            param_hint="--title",
        )
    try:
        derived_slug = slug_from_title(title)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--title") from exc
    if branch_type is not None and branch_type != derived_type:
        raise typer.BadParameter(
            f"Title {title!r} derives type {derived_type!r}, but --type {branch_type!r} was given.",
            param_hint="--type",
        )
    if slug is not None and slug != derived_slug:
        raise typer.BadParameter(
            f"Title {title!r} derives slug {derived_slug!r}, but --slug {slug!r} was given.",
            param_hint="--slug",
        )
    return derived_type, derived_slug


@worktrees_app.command("add")
def worktrees_add(
    issue: Annotated[
        int,
        typer.Argument(min=1, help=HELP.repos.worktrees_add_issue),
    ],
    branch_type: Annotated[
        str | None,
        typer.Option("--type", help=HELP.repos.worktrees_add_type),
    ] = None,
    slug: Annotated[
        str | None,
        typer.Option("--slug", help=HELP.repos.worktrees_add_slug),
    ] = None,
    title: Annotated[
        str | None,
        typer.Option("--title", help=HELP.options.title),
    ] = None,
    repo_dir: Annotated[
        Path | None,
        typer.Option("--repo-dir", "-r", help=HELP.repos.worktrees_repo_dir),
    ] = None,
    reclaim: Annotated[
        bool,
        typer.Option("--reclaim/--no-reclaim", help=HELP.repos.worktrees_add_reclaim),
    ] = True,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help=HELP.options.dry_run),
    ] = False,
    scratch_max_age: Annotated[
        str | None,
        typer.Option("--scratch-max-age", help=HELP.repos.worktrees_scratch_max_age),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.repos.worktrees_json),
    ] = False,
) -> None:
    """Create the worktree of an issue on <type>/<issue>-<slug> at the fetched origin/main.

    The command reads the branches of origin before it removes the worktrees of merged pull
    requests under the agent worktrees folder, as prune --confirm does, because a merged worktree
    still holds its issue: a read that fails removes no worktree and leaves the HEAD of the clone as
    it was. It keeps a worktree outside that folder and a worktree that holds ignored data files,
    and names each; regenerable caches, such as .venv, are no data. Then it refuses an issue that a
    worktree,
    the standard directory or a pushed branch of origin already holds. A pushed branch whose
    commits past origin/main all have the App as author is a staged branch: the command adds the
    worktree on it and takes --type and --slug from it. After the worktree exists, the command
    claims the issue for an agent with the label owner/agent, and sets the Status In Progress
    when the item is New, Ready or Planned, or has no Status. It only warns if the claim or the
    Status write fails.
    """
    if title is not None:
        branch_type, slug = _resolve_branch_from_title(title, branch_type, slug)
    is_plan = dry_run or is_dry_run()
    if is_plan and (branch_type is None or slug is None):
        raise typer.BadParameter(MESSAGES.repos.worktrees_add_dry_run_needs_options)
    if branch_type is not None and branch_type not in CONST_BRANCH_TYPES:
        raise typer.BadParameter(
            MESSAGES.repos.worktrees_add_bad_type.format(
                type=branch_type, types=", ".join(CONST_BRANCH_TYPES)
            ),
            param_hint="--type",
        )
    if slug is not None and not is_valid_slug(slug):
        raise typer.BadParameter(
            MESSAGES.repos.worktrees_add_bad_slug.format(slug=slug), param_hint="--slug"
        )
    root = (repo_dir or find_repo_root()).resolve()
    resolved = resolve_format(output_format, json_output=json_output)
    origin = PreReadOrigin(root, read_remote_heads(root)) if reclaim and not is_plan else None
    reclaimed = reclaim_merged_worktrees(root, dry_run=is_plan) if reclaim else ReclaimResult()
    if resolved == CONST_OUTPUT_FORMAT_TABLE:
        # Each removal is shown before a later refusal can hide it.
        for item in [*reclaimed.removed, *reclaimed.kept]:
            _render_prune_item(item)
    report = _claimed(
        add_worktree(
            root,
            issue=issue,
            type_=branch_type,
            slug=slug,
            dry_run=is_plan,
            reclaim=reclaimed,
            origin=origin,
        ),
        origin=get_repo_origin_name(root),
        dry_run=is_plan,
    )

    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(), resolved)
    else:
        _render_add_report(report)
        _render_claim(report)


@worktrees_app.command("prune")
@dry_run_class("request-plan")
def worktrees_prune(
    repo_dir: Annotated[
        Path | None,
        typer.Option("--repo-dir", "-r", help=HELP.repos.worktrees_repo_dir),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force", "-f", help=HELP.repos.worktrees_force),
    ] = False,
    confirm: Annotated[
        bool,
        typer.Option("--confirm", help=HELP.repos.worktrees_confirm),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help=HELP.options.dry_run),
    ] = False,
    scratch_max_age: Annotated[
        str | None,
        typer.Option("--scratch-max-age", help=HELP.repos.worktrees_scratch_max_age),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help=HELP.repos.worktrees_json),
    ] = False,
) -> None:
    """Remove the worktrees whose tip heads a merged pull request; preview unless --confirm.

    Prune removes only a clean, unlocked worktree under the managed folder (.data/agent/worktrees
    by default) that holds no ignored data file. It keeps a worktree outside that folder, also a
    record whose directory is missing, and a worktree that holds ignored data files, and it reads
    no pull request for them. An ignored data file is a file that .gitignore hides, but the
    regenerable caches, scratch and build outputs, such as .venv, .pytest_cache, dist, .data/cache
    and .data/agent/scratch, are no data. Without --confirm it reads GitHub and removes nothing; --dry-run makes no
    request. --force removes every worktree but the main worktree and the worktree that
    holds the current directory, whatever its state or folder.
    """
    from devops_cli.config.defaults import DEFAULT_CLEAN_WORKSPACE_DAYS
    from devops_cli.git.agent_scratch import (
        merge_scratch_into_report,
        parse_scratch_max_age,
        prune_scratch,
    )

    is_plan = dry_run or is_dry_run()
    if is_plan and confirm:
        print_error(MESSAGES.repos.worktrees_dry_run_confirm)
        raise typer.Exit(1)
    age_label = scratch_max_age or f"{DEFAULT_CLEAN_WORKSPACE_DAYS}d"
    max_age_seconds = parse_scratch_max_age(age_label)
    root = (repo_dir or find_repo_root()).resolve()
    entries = inventory_worktrees(root)
    origin = get_repo_origin_name(root)
    folder = managed_folder(root).resolve()
    if is_plan:
        report = plan_prune(entries, repo=origin, managed_root=folder, force=force)
        scratch_items = prune_scratch(
            root,
            max_age_seconds=max_age_seconds,
            age_label=age_label,
            agent_root=folder.parent,
            confirm=False,
        )
    else:
        report = prune_worktrees(
            root, entries, repo=origin, managed_root=folder, force=force, confirm=confirm
        )
        scratch_items = prune_scratch(
            root,
            max_age_seconds=max_age_seconds,
            age_label=age_label,
            agent_root=folder.parent,
            confirm=confirm,
        )
    report = merge_scratch_into_report(report, scratch_items)

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(), resolved)
    else:
        _render_prune_report(report, dry_run=is_plan, confirm=confirm)
    if report.failed_count:
        raise typer.Exit(1)


# =============================================================================
# Command: devops repos onboard
# =============================================================================


class OnboardVisibility(StrEnum):
    """The visibility of a repository that `--create` makes."""

    PUBLIC = "public"
    PRIVATE = "private"


class OnboardReleaseType(StrEnum):
    """The release types of release-please that the template asks."""

    SIMPLE = "simple"
    PYTHON = "python"
    NODE = "node"


def _onboard_rows(only: str | None) -> frozenset[int] | None:
    """The row numbers of `--only`, or None for every row."""
    from devops_cli.github.onboard.run import ROW_NAMES

    if only is None:
        return None
    try:
        rows = frozenset(int(part) for part in only.split(",") if part.strip())
    except ValueError:
        rows = frozenset({-1})
    if not rows or not rows <= set(ROW_NAMES):
        raise typer.BadParameter(
            MESSAGES.repos.onboard_only_invalid.format(value=only, last=max(ROW_NAMES))
        )
    return rows


def _onboard_targets(repo: str | None, *, all_repos: bool, confirm: bool) -> list[str]:
    """The repositories of the run: the argument, or each of service.repos with --all."""
    if all_repos:
        if confirm:
            raise typer.BadParameter(MESSAGES.repos.onboard_all_confirm)
        targets = list(load_settings().service.repos)
        if not targets:
            raise typer.BadParameter(MESSAGES.repos.onboard_all_empty)
        return targets
    if repo is None:
        raise typer.BadParameter(MESSAGES.repos.onboard_target_needed)
    return [repo]


def _run_onboard_targets(
    targets: list[str],
    options_for: Callable[[str], OnboardOptions],
    *,
    all_repos: bool,
) -> tuple[bool, bool]:
    """Run onboarding for `targets`, consolidate once-only steps, and return whether any report
    drifts and whether any report failed (#10632)."""
    from devops_cli.github.onboard.drift import DriftCounts, drift_counts, record_drift
    from devops_cli.github.onboard.model import OnboardReport
    from devops_cli.github.onboard.run import (
        onboard_repository,
        render_once_only_steps,
        render_report,
    )
    from devops_cli.github.session import get_github_session

    settings = load_settings()
    session = get_github_session()
    drifting = False
    failed = False
    drift: list[DriftCounts] = []
    reports: list[OnboardReport] = []
    multi = len(targets) > 1
    for target in targets:
        report = onboard_repository(options_for(target), session=session, settings=settings)
        reports.append(report)
        write_stdout(render_report(report, include_once_only=not multi) + "\n")
        drifting = drifting or report.drifting
        failed = failed or report.failed
        if all_repos:
            drift.append(drift_counts(report))
            record_drift(drift[-1])
    if multi:
        once_only = render_once_only_steps(reports)
        if once_only:
            write_stdout("\n" + once_only + "\n")
    for counts in drift:
        state = counts.state.value.replace("_", " ")
        write_stdout(
            MESSAGES.repos.onboard_drift_line.format(
                repo=counts.repo,
                state=state,
                drift=counts.drift,
                not_readable=counts.not_readable,
            )
            + "\n"
        )
    return drifting, failed


@app.command("onboard", help=HELP.repos.onboard)
@dry_run_class("request-plan")
@trace_span("repos.onboard")
def onboard(
    repo: Annotated[str | None, typer.Argument(help=HELP.repos.onboard_repo)] = None,
    all_repos: Annotated[bool, typer.Option("--all", help=HELP.repos.onboard_all)] = False,
    plan: Annotated[bool, typer.Option("--plan", help=HELP.repos.onboard_plan)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.repos.onboard_dry_run)] = False,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.repos.onboard_confirm)] = False,
    create: Annotated[bool, typer.Option("--create", help=HELP.repos.onboard_create)] = False,
    visibility: Annotated[
        OnboardVisibility | None,
        typer.Option("--visibility", help=HELP.repos.onboard_visibility),
    ] = None,
    scope: Annotated[
        list[str] | None, typer.Option("--scope", help=HELP.repos.onboard_scope)
    ] = None,
    release_flow: Annotated[
        bool | None,
        typer.Option("--release-flow/--no-release-flow", help=HELP.repos.onboard_release_flow),
    ] = None,
    release_type: Annotated[
        OnboardReleaseType | None,
        typer.Option("--release-type", help=HELP.repos.onboard_release_type),
    ] = None,
    template_ref: Annotated[
        str | None, typer.Option("--template-ref", help=HELP.repos.onboard_template_ref)
    ] = None,
    release_key_file: Annotated[
        Path | None,
        typer.Option(
            "--release-key-file",
            exists=True,
            dir_okay=False,
            help=HELP.repos.onboard_release_key_file,
        ),
    ] = None,
    rotate_release_key: Annotated[
        bool, typer.Option("--rotate-release-key", help=HELP.repos.onboard_rotate_release_key)
    ] = False,
    no_deploy: Annotated[
        bool, typer.Option("--no-deploy", help=HELP.repos.onboard_no_deploy)
    ] = False,
    service: Annotated[bool, typer.Option("--service", help=HELP.repos.onboard_service)] = False,
    k8s_dir: Annotated[
        Path | None,
        typer.Option(
            "--k8s-dir",
            help=HELP.repos.onboard_k8s_dir,
        ),
    ] = None,
    only: Annotated[str | None, typer.Option("--only", help=HELP.repos.onboard_only)] = None,
    exit_zero: Annotated[
        bool, typer.Option("--exit-zero", help=HELP.repos.onboard_exit_zero)
    ] = False,
) -> None:
    """Onboard one repository, or check the drift of each repository of service.repos.

    `--plan` (the default) reads only, `--dry-run` sends no request, and `--confirm` writes only
    the differences. The output ends with the steps that only a person can do.
    """
    from devops_cli.github.onboard.model import OnboardOptions
    from devops_cli.github.onboard.run import planned_requests
    from devops_cli.github.repo_ref import RepoRef

    if sum((plan, dry_run, confirm)) > 1:
        raise typer.BadParameter(MESSAGES.repos.onboard_modes_exclusive)
    if create and visibility is None:
        raise typer.BadParameter(MESSAGES.repos.onboard_create_visibility)
    if exit_zero and not all_repos:
        raise typer.BadParameter(MESSAGES.repos.onboard_exit_zero_needs_all)
    rows = _onboard_rows(only)
    targets = _onboard_targets(repo, all_repos=all_repos, confirm=confirm)

    def options_for(target: str) -> OnboardOptions:
        return OnboardOptions(
            repo=RepoRef(target),
            confirm=confirm,
            workdir=Path.cwd(),
            create=create,
            visibility=visibility.value if visibility else None,
            scopes=tuple(scope or ()),
            release_flow=release_flow,
            release_type=release_type.value if release_type else None,
            template_ref=template_ref,
            release_key_file=release_key_file,
            rotate_release_key=rotate_release_key,
            deploy=not no_deploy,
            service=service,
            only=rows,
            k8s_dir=k8s_dir,
        )

    if dry_run or is_dry_run():
        texts = MESSAGES.repos
        template = load_settings().github.template_repository
        for target in targets:
            reads, writes = planned_requests(options_for(target), template)
            render_request_plan(texts.onboard_plan_title.format(target=target), [])
            render_request_plan(texts.onboard_plan_reads, reads)
            render_request_plan(texts.onboard_plan_writes, writes, [texts.onboard_plan_note])
        return
    drifting, failed = _run_onboard_targets(targets, options_for, all_repos=all_repos)
    if exit_zero or not (drifting or failed):
        return
    # Drift in a plan is the answer of the check: exit 1, status `verdict`. A failure, or any
    # finding of a `--confirm` run, is a command error (#10632).
    if failed or confirm:
        raise typer.Exit(1)
    raise VerdictExit(1)
