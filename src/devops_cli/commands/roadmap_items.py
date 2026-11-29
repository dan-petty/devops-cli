"""Item operations and plan-inspection commands for `devops roadmap`: plan-check, plan-recheck,
explain, follow, inbox, registries, return, claim and release."""

from __future__ import annotations

import json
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
from devops_cli.config.constants import CONST_OUTPUT_FORMAT_TABLE
from devops_cli.config.defaults import DEFAULT_LOG_TAIL_LINES
from devops_cli.core.repo import find_repo_root
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions.config import ConfigurationError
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
def plan_check_cmd(
    pull_request: Annotated[int, typer.Argument(min=1, help=HELP.roadmap.plan_check_arg)],
    repo: RepoOption = None,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.roadmap.plan_check_json)] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.plan_check_dry_run)
    ] = False,
) -> None:
    """Check a plan pull request with the stage gates and the checks of the pull request."""
    target = _target(repo)
    from devops_cli.openspec.tool import isolated_openspec
    from devops_cli.roadmap.plan_check import plan_check, plan_check_requests

    if dry_run or is_dry_run():
        render_dry_run("plan-check", target, plan_check_requests(target, pull_request))
        return
    with _exit_on_failure("Could not check the plan"):
        root = find_repo_root(Path.cwd())
        with isolated_openspec(root) as tool:
            result = plan_check(target, pull_request, root, tool=tool)
    if json_output:
        write_stdout(json.dumps([problem.as_dict() for problem in result.problems]) + "\n")
    else:
        for problem in result.problems:
            write_stdout(problem.line + "\n")
    if not result.ok:
        raise typer.Exit(1)


def _recheck_branches(target: str, source: Path | None, *, confirm: bool) -> None:
    """Judge the change folder of each open draft plan pull request of `target`, and with `confirm`,
    rebase, rewrite and push each branch whose rewrite changes a file."""
    from devops_cli.github.session import get_github_session
    from devops_cli.openspec.tool import isolated_openspec
    from devops_cli.roadmap.plan_branches import render_branch_run, rewrite_open_branches
    from devops_cli.roadmap.run import model_clone

    with _exit_on_failure("Could not check the open plan branches again"):
        _, store = _open_store(target)
        with isolated_openspec() as tool:
            run = rewrite_open_branches(
                store,
                get_github_session().client,
                target,
                source or model_clone(target),
                tool=tool,
                confirm=confirm,
            )
    write_stdout(render_branch_run(run) + "\n")


def _refuse_recheck_options(
    *,
    source: Path | None,
    branch: str | None,
    branches: bool,
    base: str | None,
    candidate: Path | None,
    json_output: bool,
    confirm: bool,
) -> None:
    """Refuse the options of `plan-recheck` that do not go together."""
    if confirm and source is None:
        _refuse(MESSAGES.roadmap.plan_rewrite_need_source)
    if branches and branch is not None:
        _refuse(MESSAGES.roadmap.plan_recheck_branches_with_branch)
    if branches and json_output:
        _refuse(MESSAGES.roadmap.plan_recheck_branches_json)
    if base is not None and branch is None:
        _refuse(MESSAGES.roadmap.plan_recheck_base_needs_branch)
    if candidate is not None and base is None:
        _refuse(MESSAGES.roadmap.plan_recheck_candidate_needs_base)


@dry_run_class("request-plan")
def plan_recheck_cmd(
    repo: RepoOption = None,
    source: Annotated[
        Path | None, typer.Option("--source", help=HELP.roadmap.plan_recheck_source)
    ] = None,
    branch: Annotated[
        str | None, typer.Option("--branch", help=HELP.roadmap.plan_recheck_branch)
    ] = None,
    branches: Annotated[
        bool, typer.Option("--branches", help=HELP.roadmap.plan_recheck_branches)
    ] = False,
    base: Annotated[str | None, typer.Option("--base", help=HELP.roadmap.plan_recheck_base)] = None,
    candidate: Annotated[
        Path | None, typer.Option("--candidate", help=HELP.roadmap.plan_recheck_candidate)
    ] = None,
    issues: Annotated[
        Path | None, typer.Option("--issues", help=HELP.roadmap.plan_recheck_issues)
    ] = None,
    json_output: Annotated[
        bool, typer.Option("--json", help=HELP.roadmap.plan_recheck_json)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.plan_recheck_dry_run)
    ] = False,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.plan_recheck_confirm)
    ] = False,
) -> None:
    """Judge each change folder on the default branch again, with one result for each. With a
    branch, compare its refusals with those of the default branch. With --branches, judge the change
    folder of each open plan branch, and with --confirm, rebase, rewrite and push it. With
    --confirm, write the rewrite of each `rewrite` folder to the working tree of --source. With
    --base, judge only the folders that the branch changes from the base, with the rules of the
    stage plan, and exit 1 when one is not ok (#6705)."""
    _one_mode(dry_run=dry_run, confirm=confirm)
    _refuse_recheck_options(
        source=source,
        branch=branch,
        branches=branches,
        base=base,
        candidate=candidate,
        json_output=json_output,
        confirm=confirm,
    )
    target = _target(repo)
    from devops_cli.openspec.tool import isolated_openspec
    from devops_cli.roadmap.clone_git import default_branch
    from devops_cli.roadmap.plan_recheck import (
        GIT_OPERATION,
        ListingIssues,
        recheck_plans,
        render_recheck,
    )
    from devops_cli.roadmap.plan_rewrite import write_rewrite
    from devops_cli.roadmap.request_plan import branches_requests, plan_recheck_requests
    from devops_cli.roadmap.run import model_clone

    if dry_run or is_dry_run():
        reads, writes = (
            branches_requests(target)
            if branches
            else plan_recheck_requests(target, branch, base=base, listing=issues is not None)
        )
        render_dry_run("plan-recheck", target, reads, writes)
        return
    if branches:
        _recheck_branches(target, source, confirm=confirm)
        return
    with _exit_on_failure("Could not check the plans again"):
        issue_reads = (
            ListingIssues.parse(issues.read_bytes())
            if issues is not None
            else _open_store(target)[1]
        )
        clone = source or model_clone(target)
        with isolated_openspec() as tool:
            recheck = recheck_plans(
                clone,
                issue_reads,
                tool=tool,
                branch=branch,
                base=base,
                default=None if base is None else default_branch(clone, operation=GIT_OPERATION),
                candidate=None if candidate is None else candidate.read_text(encoding="utf-8"),
            )
    if json_output:
        write_stdout(json.dumps(recheck.as_dict()) + "\n")
    else:
        write_stdout(render_recheck(recheck) + "\n")
    if base is not None and recheck.branch is not None and recheck.branch.failed:
        raise typer.Exit(1)
    if confirm and source is not None:
        with _exit_on_failure("Could not write the rewritten plans"):
            rewrites = [r.rewrite for r in recheck.records if r.rewrite is not None]
            written = write_rewrite(source, rewrites)
        if written and not json_output:
            write_stdout(
                MESSAGES.roadmap.plan_rewrite_changed.format(count=len(written), source=source)
                + "\n"
            )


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
    trace: Annotated[bool, typer.Option("--trace", help=HELP.roadmap.explain_trace)] = False,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.roadmap.explain_json)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.explain_dry_run)] = False,
) -> None:
    """Say whether the stage job and the implement job take an issue, and why not. With --trace,
    print the trace of the last run of the implement job instead. With --json, print the totals of
    that run as a JSON object."""
    from devops_cli.roadmap.explain import (
        explain_item,
        read_trace,
        render_explanation,
        render_trace,
    )
    from devops_cli.roadmap.implement.implement import parse_implement_filters
    from devops_cli.roadmap.request_plan import explain_requests
    from devops_cli.roadmap.run import model_clone
    from devops_cli.roadmap.stage.stage import parse_filters

    if json_output and trace:
        _refuse(MESSAGES.roadmap.explain_json_with_trace)
    target = _target(repo)
    if dry_run or is_dry_run():
        reads, writes = explain_requests(target, item=item, trace=trace)
        render_dry_run("explain", target, reads, writes)
        return
    if trace:
        with _exit_on_failure("Could not read the trace"):
            _, store = _open_store(target)
            report = render_trace(read_trace(store, item), number=item)
        write_stdout(report + "\n")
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
    if json_output:
        write_stdout(json.dumps(explained.as_dict()) + "\n")
    else:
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
    """Print the trace of the last implement run of an issue as the table of the pull request
    comment, then the masked tail of the log of the pod of its runner Job while the Job runs."""
    from devops_cli.k8s.cluster_job_api import ClusterJobs
    from devops_cli.roadmap.follow import follow_state, render_recorded
    from devops_cli.roadmap.follow_live import live_lines
    from devops_cli.roadmap.request_plan import explain_requests

    target = _target(repo)
    if dry_run or is_dry_run():
        reads, writes = explain_requests(target, item=item, trace=True)
        render_dry_run("follow", target, reads, writes)
        return
    with _exit_on_failure("Could not read the run"):
        _, store = _open_store(target)
        held = store.item(item)
    if held is None:
        _refuse(MESSAGES.roadmap.claim_not_item.format(number=item))
    state = follow_state(held, item)
    recorded = render_recorded(state)
    if recorded:
        write_stdout(recorded + "\n")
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
    """List what waits for a person in each repository, each line with its age and the step
    that clears it. Without --repo, the repositories are those of service.repos. A line of kind
    `owner` is an open owner question, and its step is the comment that answers it."""
    from datetime import UTC, datetime

    from devops_cli.config.settings import load_settings
    from devops_cli.roadmap.inbox import emit_inbox_counts, read_inbox, render_inbox
    from devops_cli.roadmap.request_plan import inbox_requests

    kinds = None if kind is None else frozenset({kind})
    settings = load_settings()
    targets = _inbox_repos(repo, settings.service.repos)
    if dry_run or is_dry_run():
        for target in targets:
            reads, writes = inbox_requests(target)
            render_dry_run("inbox", target, reads, writes)
        return
    for target in targets:
        with _exit_on_failure("Could not read the inbox"):
            _, store = _open_store(target)
            inbox = read_inbox(
                store,
                repo=target,
                now=datetime.now(UTC),
                planned_limit=settings.roadmap.stage.planned_limit,
                draft_days=settings.roadmap.inbox.draft_days,
                wait_days=settings.roadmap.inbox.wait_days,
            )
        emit_inbox_counts(inbox, repo=target)
        write_stdout(render_inbox(inbox, repo=target, kinds=kinds) + "\n")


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
