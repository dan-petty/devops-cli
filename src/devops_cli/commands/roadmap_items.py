"""Item operations and inspection commands for `devops roadmap`: explain, follow, inbox,
registries, return, claim and release."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Final

import typer

from devops_cli.commands.roadmap_shared import (
    RepoOption,
    _exit_on_failure,
    _one_mode,
    _open_store,
    _refuse,
    _target,
)
from devops_cli.config.constants import (
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_OUTPUT_FORMAT_TABLE,
)
from devops_cli.config.defaults import DEFAULT_LOG_TAIL_LINES
from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    print_error,
    print_success,
    print_table,
    print_warning,
    render_table,
    write_stderr,
    write_stdout,
)
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.roadmap.claim import (
    Claimant,
    apply_claim,
    dry_run_claim,
    plan_claim,
    render_claim_plan,
)
from devops_cli.roadmap.inbox_kind import InboxKind
from devops_cli.roadmap.request_plan import render_dry_run

if TYPE_CHECKING:
    from devops_cli.roadmap.registry_audit import RegistryAudit, RegistryFinding


@dry_run_class("request-plan")
def explain_cmd(
    item: Annotated[int, typer.Argument(min=1, help=HELP.roadmap.explain_arg)],
    repo: RepoOption = None,
    source: Annotated[
        Path | None, typer.Option("--source", help=HELP.roadmap.explain_source)
    ] = None,
    filters: Annotated[
        list[str] | None, typer.Option("--filter", help=HELP.roadmap.explain_filter)
    ] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", min=1, help=HELP.roadmap.explain_limit)
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.explain_dry_run)] = False,
) -> None:
    """Say whether the stage job and the implement job take an issue, and why not."""
    from devops_cli.roadmap.explain import explain_item, render_explanation
    from devops_cli.roadmap.implement.implement import parse_implement_filters
    from devops_cli.roadmap.request_plan import explain_requests
    from devops_cli.roadmap.run import model_clone
    from devops_cli.roadmap.stage.stage import parse_filters

    target = _target(repo)
    if dry_run or is_dry_run():
        reads, writes = explain_requests(target, item=item)
        render_dry_run("explain", target, reads, writes)
        return
    with _exit_on_failure("Could not read the options"):
        stage_filters = parse_filters(filters or ())
        implement_filters = parse_implement_filters(filters or ())
    with _exit_on_failure("Could not explain the issue"):
        _, store = _open_store(target)
        explained = explain_item(
            store,
            repo=target,
            source=source or model_clone(target),
            number=item,
            stage_filters=stage_filters,
            implement_filters=implement_filters,
            stage_limit=limit,
            implement_limit=limit,
        )
    write_stdout(render_explanation(explained) + "\n")


@dry_run_class("request-plan")
def follow_cmd(
    item: Annotated[int, typer.Argument(min=1, help=HELP.roadmap.follow_arg)],
    repo: RepoOption = None,
    lines: Annotated[
        int, typer.Option("--lines", min=1, help=HELP.roadmap.follow_lines)
    ] = DEFAULT_LOG_TAIL_LINES,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.follow_dry_run)] = False,
) -> None:
    """Print the runner Job of the last implement run of an issue, and the masked tail of the log
    of its pod while the Job runs."""
    from devops_cli.k8s.cluster_job_api import ClusterJobs
    from devops_cli.roadmap.follow import follow_state, render_state
    from devops_cli.roadmap.follow_live import live_lines
    from devops_cli.roadmap.request_plan import follow_requests

    target = _target(repo)
    if dry_run or is_dry_run():
        reads, writes = follow_requests(target, item=item)
        render_dry_run("follow", target, reads, writes)
        return
    with _exit_on_failure("Could not read the run"):
        _, store = _open_store(target)
        held = store.item(item)
    if held is None:
        _refuse(MESSAGES.roadmap.claim_not_item.format(number=item))
    state = follow_state(held, item)
    if shown := render_state(state):
        write_stdout(shown + "\n")
    if state.job is not None and state.job_state is None:
        with _exit_on_failure("Could not read the live log"):
            live = live_lines(ClusterJobs(), state.job, lines)
        if live:
            write_stdout("\n".join(live) + "\n")


@dry_run_class("request-plan")
def inbox_cmd(
    repo: RepoOption = None,
    kind: Annotated[InboxKind | None, typer.Option("--kind", help=HELP.roadmap.inbox_kind)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.inbox_dry_run)] = False,
) -> None:
    """List what waits for an agent or a person in each repository, each line with its age and
    the step that clears it. Without --repo, the repositories are those of service.repos. A line
    of kind `owner` is an open owner question, and its step is the comment that answers it."""
    from datetime import UTC, datetime

    from devops_cli.argo.client import read_application
    from devops_cli.config.constants import CONST_ROADMAP_INBOX_DIGEST_APPLICATION
    from devops_cli.config.settings import load_settings
    from devops_cli.github.metrics import stalled_items
    from devops_cli.roadmap.inbox import (
        emit_inbox_counts,
        read_inbox,
        render_inbox,
        stalled_lines,
    )
    from devops_cli.roadmap.inbox_digest import read_digest_lines
    from devops_cli.roadmap.request_plan import digest_requests, inbox_requests
    from devops_cli.roadmap.run import model_clone

    kinds = None if kind is None else frozenset({kind})
    settings = load_settings()
    targets = _inbox_repos(repo, settings.service.repos)
    if dry_run or is_dry_run():
        for position, target in enumerate(targets):
            reads, writes = inbox_requests(target, stalled=kind is InboxKind.STALLED)
            cluster_reads = digest_requests() if position == 0 else ()
            render_dry_run("inbox", target, (*reads, *cluster_reads), writes)
        return
    # The digest lines are the state of the cluster, not of a repository: the first repository of
    # the run lists them once (#4832).
    cluster_lines = read_digest_lines(
        CONST_ROADMAP_INBOX_DIGEST_APPLICATION, lambda name: read_application(settings, name)
    )
    for position, target in enumerate(targets):
        with _exit_on_failure("Could not read the inbox"):
            _, store = _open_store(target)
            stalled = (
                stalled_lines(
                    stalled_items(
                        store,
                        target,
                        lambda: datetime.now(UTC),
                        source=model_clone(target),
                    ),
                    target,
                )
                if kind is InboxKind.STALLED
                else []
            )
            inbox = read_inbox(
                store,
                repo=target,
                now=datetime.now(UTC),
                planned_limit=settings.roadmap.stage.planned_limit,
                draft_days=settings.roadmap.inbox.draft_days,
                wait_days=settings.roadmap.inbox.wait_days,
                cluster_lines=(*(cluster_lines if position == 0 else ()), *stalled),
                archive_dir=_local_archive_dir(target),
            )
        emit_inbox_counts(inbox, repo=target)
        write_stdout(render_inbox(inbox, repo=target, kinds=kinds) + "\n")


def _local_archive_dir(repo: str) -> Path | None:
    """Return local `openspec/changes/archive` only when CWD belongs to `repo` (#8455)."""
    origin = get_repo_origin_name(Path.cwd())
    if not origin:
        return None
    try:
        if RepoRef(origin) != RepoRef(repo):
            return None
    except ValueError:
        return None
    archive_dir = find_repo_root(Path.cwd()) / CONST_OPENSPEC_CHANGES_DIR / "archive"
    return archive_dir if archive_dir.is_dir() else None


def _inbox_repos(repo: str | None, configured: Sequence[str]) -> list[str]:
    """The repositories the inbox reads: `--repo` alone when it is given, else each entry of
    `service.repos`. An empty list fails and names the setting before any store opens (#3494).
    The settings refuse an entry that is not `owner/name` (#4533)."""
    if repo is not None:
        return [_target(repo)]
    if not configured:
        raise ConfigurationError(MESSAGES.roadmap.inbox_no_repos, key="service.repos")
    return list(configured)


# The columns of the registries table: the name of the column, its style, and the row key it shows.
_REGISTRY_COLUMNS: Final[tuple[tuple[str, str, str], ...]] = (
    ("Token", "cyan", "registry_token"),
    ("Kind", "green", "kind"),
    ("Target", "white", "path"),
    ("Source", "magenta", "source"),
)
_REGISTRY_ERROR_SEVERITY: Final[str] = "error"


@dry_run_class("no-external-request")
def registries_cmd(
    path: Annotated[
        Path | None,
        typer.Option("--path", exists=True, file_okay=False, help=HELP.roadmap.registries_path),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
) -> None:
    """List each module-level REGISTRY_COUNTS entry of the test modules and audit them."""
    from devops_cli.roadmap.registry_audit import audit_registries

    fmt = resolve_format(output_format, json_output=json_output)
    audit = audit_registries(path if path is not None else find_repo_root())
    _print_registries(audit, fmt)
    if not audit.ok:
        raise typer.Exit(1)


def _registry_rows(audit: RegistryAudit) -> list[dict[str, str]]:
    """Each declared entry of `audit` as one row: its token, its kind, its target path and its
    source `path:line`.

    The key of the token is `registry_token`, not `token`: the secret masker rewrites a value
    after the keyword `token` and a colon, so a `token` key would replace a token with
    `<masked-token>` in the JSON and the YAML."""
    return [
        {
            "registry_token": entry.token,
            "kind": entry.kind,
            "path": entry.path,
            "source": f"{entry.declaring_path}:{entry.line}",
        }
        for entry in audit.entries
    ]


def _print_registries(audit: RegistryAudit, fmt: str) -> None:
    """Print the declared entries in `fmt`, then each finding and the count of valid declarations.
    A machine-readable format keeps standard output to the rows alone."""
    rows = _registry_rows(audit)
    if fmt == CONST_OUTPUT_FORMAT_TABLE:
        print_table(
            render_table(
                title="Test registry declarations",
                columns=[(name, style) for name, style, _key in _REGISTRY_COLUMNS],
                rows=[[row[key] for _name, _style, key in _REGISTRY_COLUMNS] for row in rows],
            )
        )
    else:
        emit_serialized(rows, fmt)
    _print_registry_findings(audit.findings)
    count = f"Valid declarations: {len(audit.valid_declarations)}"
    if fmt == CONST_OUTPUT_FORMAT_TABLE:
        print_success(count)
    else:
        write_stderr(count + "\n")


def _print_registry_findings(findings: Sequence[RegistryFinding]) -> None:
    """Report each finding of the audit as one line, with its `path:line`."""
    for finding in findings:
        line = f"{finding.source}: {finding.message}"
        if finding.severity == _REGISTRY_ERROR_SEVERITY:
            print_error(line, safe=True)
        else:
            print_warning(line, to_stderr=True, safe=True)


def _resolve_comment(comment: str, comment_file: Path | None) -> str:
    """Extract comment text from inline option or file, raising if invalid or missing."""
    clean = comment.strip()
    if comment_file is not None:
        if not comment_file.is_file():
            print_error(f"Comment file not found: {comment_file}")
            raise typer.Exit(1)
        clean = comment_file.read_text(encoding="utf-8").strip()
    if not clean:
        print_error("An evidence comment is required (--comment or --comment-file).")
        raise typer.Exit(1)
    return clean


@dry_run_class("request-plan")
def return_cmd(
    item: Annotated[int, typer.Argument(help=HELP.roadmap.return_item_arg)],
    comment: Annotated[str, typer.Option("--comment", "-c", help=HELP.roadmap.return_comment)] = "",
    comment_file: Annotated[
        Path | None, typer.Option("--comment-file", help=HELP.roadmap.return_comment_file)
    ] = None,
    repo: RepoOption = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.return_dry_run)] = False,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.return_confirm)] = False,
) -> None:
    """Return an item to New on the roadmap with an evidence comment."""
    _one_mode(dry_run=dry_run, confirm=confirm)
    clean_comment = _resolve_comment(comment, comment_file)
    target = _target(repo)

    from devops_cli.roadmap.return_item import (
        apply_return,
        dry_run_return,
        plan_return,
        render_return_plan,
    )

    if dry_run or is_dry_run():
        reads, writes = dry_run_return(target, item)
        render_dry_run("return", target, reads, writes)
        return

    with _exit_on_failure("Could not return roadmap item"):
        _, store = _open_store(target)
        plan = plan_return(store, item, clean_comment, target)
        if not confirm:
            write_stdout(render_return_plan(plan) + "\n\nPlan only: pass --confirm to apply.\n")
            return
        apply_return(store, plan)
        print_success(f"Returned item #{item} to New and posted evidence comment.")


@dry_run_class("request-plan")
def close_after_cmd(
    item: Annotated[int, typer.Argument(help=HELP.roadmap.close_after_item)],
    when: Annotated[str, typer.Argument(help=HELP.roadmap.close_after_time)],
    repo: RepoOption = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.close_after_dry_run)
    ] = False,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.close_after_confirm)
    ] = False,
) -> None:
    """Post the close-after marker of an issue."""
    from devops_cli.roadmap.close_after import parse_close_after, render_close_after

    _one_mode(dry_run=dry_run, confirm=confirm)
    moment = parse_close_after(f"<!-- devops-close-after {when} -->")
    if moment is None:
        print_error(f"{when} is not a UTC time in the form YYYY-MM-DDTHH:MMZ.")
        raise typer.Exit(2)
    target = _target(repo)
    body = render_close_after(moment)
    if dry_run or is_dry_run():
        from devops_cli.roadmap.request_plan import StoreRequests

        subject = f"#{item}"
        render_dry_run(
            "close-after", target, [], list(StoreRequests(target).person_comment(subject))
        )
        return
    if not confirm:
        write_stdout(
            f"Item #{item}: post the marker\n{body}\n\nPlan only: pass --confirm to apply.\n"
        )
        return
    with _exit_on_failure("Could not post the close-after marker"):
        _, store = _open_store(target)
        store.person_comment(item, body)
    print_success(f"Posted the close-after marker on #{item}.")


def _claim_or_release(
    item: int, claimant: Claimant | None, repo: str | None, *, dry_run: bool, confirm: bool
) -> None:
    """Plan a claim of `item` as `claimant`, or its release when `claimant` is None, and write it
    only with `--confirm`."""
    _one_mode(dry_run=dry_run, confirm=confirm)
    target = _target(repo)
    if dry_run or is_dry_run():
        reads, writes = dry_run_claim(target, item)
        render_dry_run("release" if claimant is None else "claim", target, reads, writes)
        return
    texts = MESSAGES.roadmap
    with _exit_on_failure("Could not claim roadmap item"):
        _, store = _open_store(target)
        plan = plan_claim(store, item, claimant, target)
        if not confirm:
            write_stdout(f"{render_claim_plan(plan)}\n\n{texts.claim_plan_only}\n")
            return
        wrote = apply_claim(store, plan)
    if plan.target is None:
        print_success(
            (texts.claim_released if wrote else texts.claim_release_unchanged).format(number=item)
        )
    else:
        print_success(
            (texts.claim_done if wrote else texts.claim_unchanged).format(
                number=item, owner=plan.target
            )
        )


@dry_run_class("request-plan")
def claim_cmd(
    item: Annotated[int, typer.Argument(help=HELP.roadmap.claim_arg)],
    claimant: Annotated[Claimant, typer.Option("--as", help=HELP.roadmap.claim_as)],
    repo: RepoOption = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.claim_dry_run)] = False,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.claim_confirm)] = False,
) -> None:
    """Claim an item for an agent or a person with an `owner/*` label."""
    _claim_or_release(item, claimant, repo, dry_run=dry_run, confirm=confirm)


@dry_run_class("request-plan")
def release_cmd(
    item: Annotated[int, typer.Argument(help=HELP.roadmap.release_arg)],
    repo: RepoOption = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.claim_dry_run)] = False,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.release_confirm)] = False,
) -> None:
    """Release an item: remove its `owner/*` label."""
    _claim_or_release(item, None, repo, dry_run=dry_run, confirm=confirm)


@dry_run_class("no-external-request")
def intake_timing_cmd(
    path: Annotated[
        Path,
        typer.Argument(exists=True, dir_okay=False, help=HELP.roadmap.intake_timing_path),
    ],
) -> None:
    """Print a Markdown table of recorded `devops roadmap intake` phase durations."""
    from devops_cli.roadmap.intake.timing import render_timing_report

    write_stdout(render_timing_report(path) + "\n")
