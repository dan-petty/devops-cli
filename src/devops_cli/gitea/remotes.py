"""Implementation of Gitea remotes management for repositories (#1090)."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Literal, NamedTuple

import httpx2
import typer

from devops_cli.config.constants import CONST_GITEA_GIT_OUTPUT_TAIL_LINES
from devops_cli.config.settings import (
    Settings,
    dotted_set,
    get_gitea_token,
    load_settings,
    save_settings,
)
from devops_cli.core.cli import repo_label
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import get_repo_origin_name
from devops_cli.git.operations import iter_workspace_repos
from devops_cli.gitea.client import GiteaClient
from devops_cli.gitea.exceptions import GiteaAccessBlocked, GiteaError
from devops_cli.output import print_error, print_info, print_table
from devops_cli.security.sanitizer import mask_secrets

_HELPER_VALUE = "!devops repos gitea credential"
# `git config --unset-all` exits with 5 when the key is not set.
_GIT_CONFIG_KEY_MISSING = 5


class SeedResult(NamedTuple):
    """The outcome of the seed push of one clone."""

    state: Literal["pushed", "current", "planned", "no_origin", "failed"]
    # The last lines of the output of git, set when the push failed.
    error: str = ""
    # True when the output of git shows that a hook of the clone stopped the push.
    hook_failed: bool = False

    @property
    def cell(self) -> str:
        """The text of the `seeded` column of the table."""
        return {
            "pushed": "yes",
            "current": "current",
            "planned": "planned",
            "no_origin": "no origin",
            "failed": "failed",
        }[self.state]


class CloneRemotes(NamedTuple):
    """What `ensure_clone_remotes` did for one clone."""

    created_repo: bool
    protected_count: int
    remote_action: str
    seed: SeedResult


def resolve_repo_owner_name(repo_dir: Path, base_dir: Path) -> tuple[str, str]:
    """Resolve owner and name for a repository directory."""
    try:
        rel = repo_dir.resolve().relative_to(base_dir.resolve())
        parts = rel.parts
        if len(parts) == 2:
            return parts[0], parts[1]
    except ValueError:
        pass

    origin = get_repo_origin_name(repo_dir)
    if origin and "/" in origin:
        owner, name = origin.split("/", 1)
        return owner, name.removesuffix(".git")

    return "unknown", repo_dir.name


def read_default_branch(repo_dir: Path) -> str:
    """Read the clone's GitHub default branch from origin/HEAD."""
    res = run_subprocess(
        ["git", "-C", str(repo_dir), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        check=False,
        capture_output=True,
        text=True,
    )
    if res.returncode == 0 and res.stdout.strip():
        branch = res.stdout.strip().removeprefix("origin/").strip()
        if branch:
            return branch
    return "main"


def _ensure_remote_org(client: GiteaClient, owner: str, *, dry_run: bool) -> None:
    current_user = client.current_user()
    if owner != current_user.login:
        org_info = client.org(owner)
        if org_info is None and not dry_run:
            client.create_org(owner, visibility="private")


def _ensure_remote_repo(
    client: GiteaClient, owner: str, name: str, default_branch: str, *, dry_run: bool
) -> bool:
    repo_info = client.repo(owner, name)
    if repo_info is not None:
        return False
    if not dry_run:
        client.create_repo(
            owner,
            name,
            private=True,
            auto_init=False,
            default_branch=default_branch,
        )
    return True


def _ensure_remote_protections(
    client: GiteaClient,
    owner: str,
    name: str,
    default_branch: str,
    branches: Sequence[str],
    *,
    dry_run: bool,
) -> int:
    protections = client.branch_protections(owner, name)
    existing_rules = {p.rule_name for p in protections}
    patterns_to_protect = [default_branch]
    for pat in branches:
        if pat not in patterns_to_protect:
            patterns_to_protect.append(pat)

    protected_count = 0
    for idx, pat in enumerate(patterns_to_protect):
        if pat not in existing_rules:
            if not dry_run:
                client.create_branch_protection(
                    owner,
                    name,
                    rule_name=pat,
                    enable_push=True,
                    enable_force_push=False,
                    priority=idx,
                )
            protected_count += 1
    return protected_count


def _git_config(repo_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return run_subprocess(
        ["git", "-C", str(repo_dir), "config", *args],
        check=False,
        capture_output=True,
        text=True,
    )


def _git_config_must(repo_dir: Path, *args: str) -> None:
    res = _git_config(repo_dir, *args)
    if res.returncode != 0:
        raise subprocess.CalledProcessError(res.returncode, res.args, res.stdout, res.stderr)


def _remove_old_helper(repo_dir: Path, old_remote_url: str, gitea_url: str) -> None:
    """Unset the helper entries of the Gitea URL that the old remote URL named."""
    try:
        old = httpx2.URL(old_remote_url)
    except httpx2.InvalidURL:
        return
    if old.scheme not in ("http", "https") or not old.host:
        return
    old_base = str(old.copy_with(path="", query=None, fragment=None, userinfo=b""))
    if old_base == gitea_url:
        return
    res = _git_config(repo_dir, "--unset-all", f"credential.{old_base}.helper")
    if res.returncode not in (0, _GIT_CONFIG_KEY_MISSING):
        raise subprocess.CalledProcessError(res.returncode, res.args, res.stdout, res.stderr)


def _ensure_remote_git_config(
    repo_dir: Path, target_url: str, gitea_url: str, *, dry_run: bool
) -> tuple[str, bool]:
    remotes_res = run_subprocess(
        ["git", "-C", str(repo_dir), "remote", "-v"],
        check=False,
        capture_output=True,
        text=True,
    )
    remotes_lines = [line.split()[0] for line in remotes_res.stdout.splitlines() if line.strip()]
    has_origin = "origin" in remotes_lines
    if "gitea" not in remotes_lines:
        if not dry_run:
            run_subprocess(
                ["git", "-C", str(repo_dir), "remote", "add", "gitea", target_url], check=True
            )
        remote_action = "added"
    else:
        url_res = run_subprocess(
            ["git", "-C", str(repo_dir), "remote", "get-url", "gitea"],
            check=False,
            capture_output=True,
            text=True,
        )
        old_remote_url = url_res.stdout.strip()
        if old_remote_url != target_url:
            if not dry_run:
                # Unset the old helper entries first. The old URL is the only sign of them: when
                # the unset fails, the URL stays and the next run tries again.
                _remove_old_helper(repo_dir, old_remote_url, gitea_url)
                run_subprocess(
                    ["git", "-C", str(repo_dir), "remote", "set-url", "gitea", target_url],
                    check=True,
                )
            remote_action = "updated"
        else:
            remote_action = "ok"

    if not dry_run:
        # Replace the whole value list of the key, so a second run keeps one pair of entries and
        # a clone that holds duplicates from an older run is repaired.
        helper_key = f"credential.{gitea_url}.helper"
        _git_config_must(repo_dir, "--replace-all", helper_key, "")
        _git_config_must(repo_dir, "--add", helper_key, _HELPER_VALUE)
        _git_config_must(repo_dir, "checkout.defaultRemote", "origin")
        _git_config_must(repo_dir, "remote.gitea.tagOpt", "--no-tags")
    return remote_action, has_origin


def _output_tail(stdout: str, stderr: str) -> str:
    """The last lines of the output of a failed git push, with secrets masked.

    A pre-push hook writes to standard output, and git writes its own errors to standard error.
    So the cause of a failed hook is in `stdout` and the last line is in `stderr`.
    """
    lines = [line.rstrip() for line in (stdout + "\n" + stderr).splitlines() if line.strip()]
    return mask_secrets("\n".join(lines[-CONST_GITEA_GIT_OUTPUT_TAIL_LINES:]))


def _local_hook_failed(stderr: str) -> bool:
    """True when git stderr shows that a hook of the clone stopped the push.

    Git runs the pre-push hook before it sends anything. A failed hook leaves only "failed to push
    some refs" in stderr. A refusal by Gitea prints a `To <url>` line, a `remote:` line or a `! [`
    status line. A network error prints `fatal:`. A missing source ref prints `src refspec`.
    """
    lines = [line for line in stderr.splitlines() if line.strip()]
    if not any("failed to push some refs" in line for line in lines):
        return False
    return not any(
        line.startswith(("To ", "remote:", "fatal:", "error: src refspec", "error: dst refspec"))
        or line.lstrip().startswith("! [")
        for line in lines
    )


def _origin_shas(repo_dir: Path, branches: Sequence[str]) -> list[str]:
    res = run_subprocess(
        ["git", "-C", str(repo_dir), "rev-parse", *[f"refs/remotes/origin/{b}" for b in branches]],
        check=False,
        capture_output=True,
        text=True,
    )
    shas = res.stdout.split()
    return shas if res.returncode == 0 and len(shas) == len(branches) else []


def _gitea_head_shas(repo_dir: Path, branches: Sequence[str]) -> dict[str, str]:
    """The commit of each branch that Gitea already holds. Empty when git cannot read it."""
    res = run_subprocess(
        ["git", "-C", str(repo_dir), "ls-remote", "--heads", "gitea"],
        check=False,
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        return {}
    held: dict[str, str] = {}
    for line in res.stdout.splitlines():
        sha, _, ref = line.partition("\t")
        name = ref.strip().removeprefix("refs/heads/")
        if name in branches:
            held[name] = sha.strip()
    return held


def _branches_to_push(repo_dir: Path, branches: list[str]) -> list[str]:
    """The branches whose commit Gitea does not hold yet.

    Git runs the pre-push hook also when every ref is up to date, so a second run with nothing
    to push must start no push. When git cannot tell, the branch stays on the list and the push
    reports the real cause.
    """
    shas = _origin_shas(repo_dir, branches)
    if not shas:
        return branches
    held = _gitea_head_shas(repo_dir, branches)
    return [b for b, sha in zip(branches, shas, strict=True) if held.get(b) != sha]


def _seed_remote_branches(
    repo_dir: Path, default_branch: str, patterns: Sequence[str], *, dry_run: bool
) -> SeedResult:
    """Push the default branch and each matching origin branch to Gitea (#1090).

    The clone's own hooks run on this push, as on any push. A failed push is a failed seed.
    """
    if dry_run:
        return SeedResult("planned")
    branches = _collect_branches_to_sync(repo_dir, default_branch, patterns)
    pending = _branches_to_push(repo_dir, branches)
    if not pending:
        return SeedResult("current")
    push_res = run_subprocess(
        [
            "git",
            "-C",
            str(repo_dir),
            "push",
            "gitea",
            *[f"refs/remotes/origin/{b}:refs/heads/{b}" for b in pending],
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if push_res.returncode == 0:
        return SeedResult("pushed")
    return SeedResult(
        "failed",
        error=_output_tail(push_res.stdout, push_res.stderr),
        hook_failed=_local_hook_failed(push_res.stderr),
    )


def ensure_clone_remotes(
    repo_dir: Path,
    base_dir: Path,
    client: GiteaClient,
    settings: Settings,
    *,
    dry_run: bool = False,
) -> CloneRemotes:
    """Ensure Gitea repository, protection, remote URL, helper, and branch seeds."""
    owner, name = resolve_repo_owner_name(repo_dir, base_dir)
    default_branch = read_default_branch(repo_dir)

    _ensure_remote_org(client, owner, dry_run=dry_run)
    created_repo = _ensure_remote_repo(client, owner, name, default_branch, dry_run=dry_run)
    protected_count = _ensure_remote_protections(
        client, owner, name, default_branch, settings.gitea.github_branches, dry_run=dry_run
    )
    target_url = f"{settings.gitea.url}/{owner}/{name}.git"
    gitea_url = settings.gitea.url or ""
    remote_action, has_origin = _ensure_remote_git_config(
        repo_dir, target_url, gitea_url, dry_run=dry_run
    )
    if not has_origin:
        seed = SeedResult("no_origin")
    else:
        seed = _seed_remote_branches(
            repo_dir, default_branch, settings.gitea.github_branches, dry_run=dry_run
        )

    return CloneRemotes(created_repo, protected_count, remote_action, seed)


def seed_failure_message(label: str, seed: SeedResult) -> str:
    """The error text for a failed seed: the cause first, then the last lines of the git output."""
    cause = (
        "a git hook of the clone failed on the push to gitea"
        if seed.hook_failed
        else "git push to gitea failed"
    )
    head = f"{label}: seed failed, {cause}"
    return f"{head}\n{seed.error}" if seed.error else head


def _as_text(output: str | bytes | None) -> str:
    if isinstance(output, bytes):
        return output.decode(errors="replace")
    return output or ""


def git_failure_message(label: str, exc: subprocess.CalledProcessError) -> str:
    """The error text for a git call of a clone that failed: the call, then the git output."""
    words = [str(word) for word in exc.cmd]
    if words[:2] == ["git", "-C"]:
        words = words[3:]
    head = f"{label}: git failed with exit code {exc.returncode}: git {' '.join(words)}"
    tail = _output_tail(_as_text(exc.stdout), _as_text(exc.stderr))
    return mask_secrets(f"{head}\n{tail}" if tail else head)


def _collect_remotes_repos(
    root: Path,
    extra_paths: list[Path] | None,
    settings: Settings,
    *,
    dry_run: bool,
) -> list[Path]:
    if extra_paths:
        updated = False
        for p in extra_paths:
            resolved_str = str(p.resolve())
            if resolved_str not in settings.gitea.extra_checkouts:
                settings.gitea.extra_checkouts.append(resolved_str)
                updated = True
        if updated and not dry_run:
            dotted_set(settings, "gitea.extra_checkouts", settings.gitea.extra_checkouts)
            save_settings(settings, keys=("gitea.extra_checkouts",))

    repos: list[Path] = list(iter_workspace_repos(root))
    for ep_str in settings.gitea.extra_checkouts:
        ep = Path(ep_str)
        if ep.exists() and ep not in repos:
            repos.append(ep)
    return repos


def _process_remotes_clone(
    repo_dir: Path,
    root: Path,
    client: GiteaClient,
    settings: Settings,
    *,
    dry_run: bool,
) -> tuple[list[str], bool]:
    """Ensure one clone. Return its table row and whether its seed failed."""
    result = ensure_clone_remotes(repo_dir, root, client, settings, dry_run=dry_run)
    label = repo_label(repo_dir)
    seed_failed = result.seed.state == "failed"
    if seed_failed:
        # The message holds git output. Text in square brackets is no Rich markup.
        print_error(seed_failure_message(label, result.seed), prefix=False, safe=True)
    row = [
        label,
        "yes" if result.created_repo else "-",
        str(result.protected_count) if result.protected_count > 0 else "-",
        result.remote_action,
        result.seed.cell,
    ]
    return row, seed_failed


def _remotes_row_of_clone(
    repo_dir: Path,
    root: Path,
    client: GiteaClient,
    settings: Settings,
    *,
    dry_run: bool,
) -> tuple[list[str], bool]:
    """Ensure one clone. Return its table row and whether the clone failed.

    An error of the Gitea API or of a git call ends the work of this clone only: the run reports
    the clone and the cause, goes on with the next clone and exits 1 at the end. A refusal by
    Cloudflare Access stops the run, because every clone gets the same answer.
    """
    try:
        return _process_remotes_clone(repo_dir, root, client, settings, dry_run=dry_run)
    except GiteaAccessBlocked as exc:
        print_error(str(exc), prefix=False)
        raise typer.Exit(1) from exc
    except GiteaError as exc:
        print_error(f"{repo_label(repo_dir)}: {exc}", prefix=False)
    except subprocess.CalledProcessError as exc:
        # The message holds git output. Text in square brackets is no Rich markup.
        print_error(git_failure_message(repo_label(repo_dir), exc), prefix=False, safe=True)
    return [repo_label(repo_dir), "error", "-", "-", "-"], True


def run_repos_remotes(
    base_dir: Path | None = None,
    extra_paths: list[Path] | None = None,
    *,
    dry_run: bool = False,
) -> None:
    """Run devops repos remotes command across workspace clones."""
    settings = load_settings()
    if not settings.gitea.url:
        print_error(
            "Gitea URL is not configured. Run 'devops repos gitea connect'.",
            prefix=False,
        )
        raise typer.Exit(1)

    token = get_gitea_token(settings)
    if not token:
        print_error(
            "Gitea token is not set. Run 'devops config set gitea.token'.",
            prefix=False,
        )
        raise typer.Exit(1)

    root = (base_dir or settings.repos.base_dir).resolve()
    repos = _collect_remotes_repos(root, extra_paths, settings, dry_run=dry_run)

    rows: list[list[str]] = []
    has_errors = False

    with GiteaClient(settings.gitea.url, token) as client:
        for repo_dir in repos:
            if repo_dir.parent.name == "_standalone":
                print_info(f"Skipping standalone clone {repo_label(repo_dir)}", prefix=False)
                continue
            row, failed = _remotes_row_of_clone(repo_dir, root, client, settings, dry_run=dry_run)
            rows.append(row)
            has_errors = has_errors or failed

    if rows:
        print_table("Gitea remotes", ["clone", "created", "protected", "remote", "seeded"], rows)

    if has_errors:
        raise typer.Exit(1)


def extract_branch_name_from_porcelain(line: str, fallback_branches: list[str]) -> str:
    parts = line.split("\t")
    if len(parts) >= 2:
        ref_part = parts[1].strip()
        if ":" in ref_part:
            dst = ref_part.split(":", 1)[1]
            return dst.removeprefix("refs/heads/").strip()
        return ref_part.removeprefix("refs/heads/").strip()
    tokens = line.split()
    if len(tokens) >= 2:
        token = tokens[1].strip()
        if ":" in token:
            dst = token.split(":", 1)[1]
            return dst.removeprefix("refs/heads/").strip()
        return token.removeprefix("refs/heads/").strip()
    return fallback_branches[0] if fallback_branches else "main"


def _collect_branches_to_sync(
    repo_dir: Path, default_branch: str, patterns: Sequence[str]
) -> list[str]:
    refs_res = run_subprocess(
        [
            "git",
            "-C",
            str(repo_dir),
            "for-each-ref",
            "--format=%(refname:strip=3)",
            "refs/remotes/origin",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    candidates: list[str] = []
    if refs_res.returncode == 0:
        candidates = [
            line.strip()
            for line in refs_res.stdout.splitlines()
            if line.strip() and line.strip() != "HEAD"
        ]
    if default_branch and default_branch not in candidates:
        candidates.append(default_branch)

    matched: list[str] = []
    for branch in candidates:
        if branch == default_branch:
            if branch not in matched:
                matched.append(branch)
            continue
        if any(PurePosixPath(branch).full_match(pat) for pat in patterns):
            if branch not in matched:
                matched.append(branch)
    return matched


def _emit_gitea_message(
    messages: list[tuple[str, str, bool]] | None,
    kind: str,
    text: str,
) -> None:
    if messages is not None:
        messages.append((kind, text, False))
        return
    if kind == "error":
        print_error(text, prefix=False)
    else:
        print_info(text, prefix=False)


def _process_porcelain_lines(
    output: str,
    label: str,
    branches: list[str],
    *,
    messages: list[tuple[str, str, bool]] | None = None,
) -> tuple[bool, bool]:
    success = True
    has_porcelain = False
    for raw_line in output.splitlines():
        if not raw_line or raw_line.startswith("To ") or raw_line == "Done":
            continue
        flag = raw_line[0] if raw_line else ""
        if flag in ("*", " ", "+"):
            has_porcelain = True
            b_name = extract_branch_name_from_porcelain(raw_line, branches)
            _emit_gitea_message(messages, "info", f"{label}: {b_name} updated")
        elif flag == "!":
            has_porcelain = True
            b_name = extract_branch_name_from_porcelain(raw_line, branches)
            _emit_gitea_message(
                messages,
                "error",
                f"{label}: {b_name} rejected (non-fast-forward). "
                f"Inspect with: git log gitea/{b_name} ^origin/{b_name}",
            )
            success = False
        elif flag == "=":
            has_porcelain = True
    return success, has_porcelain


def sync_repo_to_gitea(
    repo_dir: Path,
    label: str,
    settings: Settings,
    *,
    messages: list[tuple[str, str, bool]] | None = None,
) -> bool:
    """Push GitHub default branch and matching configured branches to Gitea.

    A branch that Gitea holds at the same commit stays out of the push.
    """
    remotes_res = run_subprocess(
        ["git", "-C", str(repo_dir), "remote"],
        check=False,
        capture_output=True,
        text=True,
    )
    remotes = [line.strip() for line in remotes_res.stdout.splitlines() if line.strip()]
    if "origin" not in remotes:
        _emit_gitea_message(messages, "info", f"{label}: no origin")
        return True
    if "gitea" not in remotes:
        return True

    default_branch = read_default_branch(repo_dir)
    candidates = _collect_branches_to_sync(repo_dir, default_branch, settings.gitea.github_branches)
    # Git runs the pre-push hook also when every ref is current: skip the push, and so the hook.
    branches = _branches_to_push(repo_dir, candidates)
    if not branches:
        return True

    cmd = ["git", "-C", str(repo_dir), "push", "--porcelain", "gitea"] + [
        f"refs/remotes/origin/{b}:refs/heads/{b}" for b in branches
    ]
    push_res = run_subprocess(cmd, check=False, capture_output=True, text=True)
    success, has_porcelain = _process_porcelain_lines(
        push_res.stdout, label, branches, messages=messages
    )

    if push_res.returncode != 0 and not has_porcelain:
        err_msg = push_res.stderr.strip() or push_res.stdout.strip()
        _emit_gitea_message(messages, "error", f"{label}: git push gitea failed: {err_msg}")
        return False

    return success
