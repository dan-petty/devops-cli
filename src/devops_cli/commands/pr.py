"""GitHub Pull Request management and governance command group."""

from __future__ import annotations

import dataclasses
import json
import logging
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal, TextIO, cast

import typer
from typer._click.exceptions import MissingParameter
from typer.core import _TyperParameter

from devops_cli.config.constants import (
    CONST_GH_CLI,
    CONST_OPENSPEC_CONFIG_PATH,
    CONST_PR_API_STATE_MAP,
    CONST_ROADMAP_STATUS_IN_PROGRESS,
    CONST_ROADMAP_STATUS_IN_REVIEW,
)
from devops_cli.config.defaults import (
    DEFAULT_PR_CREATE_CLOSING_POLL_ATTEMPTS,
    DEFAULT_PR_CREATE_CLOSING_POLL_INTERVAL_SECONDS,
    DEFAULT_PR_LIMIT,
    DEFAULT_PR_MONITOR_TIMEOUT_SECONDS,
    DEFAULT_PR_STATE,
)
from devops_cli.core.binaries import check_binary
from devops_cli.core.cli import VerdictExit, new_typer
from devops_cli.core.passthrough import owner_repo_option_callback
from devops_cli.core.polling import poll
from devops_cli.core.process import run_subprocess
from devops_cli.dry_run import dry_run_class
from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
from devops_cli.dry_run.state import is_dry_run, set_dry_run
from devops_cli.exceptions import RoadmapImplementError, ValidationError
from devops_cli.exceptions.git import GitHubOperationError, GitHubUnreadError
from devops_cli.git.branch_form import issue_of_branch
from devops_cli.github.branch_update import (
    build_update_branch_cmd,
    failed_required_checks,
    parse_update_error,
    plan_update_single_pr,
)
from devops_cli.github.check_verdict import read_pr_checks
from devops_cli.github.client import PullStatus
from devops_cli.github.defect_classifier import (
    PRHardeningAudit,
    audit_pr_hardening,
    classify_defect_pr,
)
from devops_cli.github.error_classifier import names_rate_limit
from devops_cli.github.merge_readiness import (
    READ_FAILURE_KINDS,
    WAIT_KINDS,
    AdvisoryLevel,
    Blocker,
    BlockerKind,
    MergeReadiness,
    ReadinessOptions,
    assess_merge_readiness,
    code_scanning_blockers,
    merge_conflict,
)
from devops_cli.github.pr_monitor import (
    PRMonitorResult,
    fetch_pr_details,
)
from devops_cli.github.pr_plans import (
    issue_comment_args,
    merged_prs_payload_args,
    plan_issue_comment,
    plan_pr_check_readiness,
    plan_pr_checks,
    plan_pr_close,
    plan_pr_comment,
    plan_pr_create,
    plan_pr_diff,
    plan_pr_edit,
    plan_pr_evidence,
    plan_pr_hardening_report,
    plan_pr_list,
    plan_pr_monitor,
    plan_pr_ready,
    plan_pr_status,
    plan_pr_threads_list,
    plan_pr_threads_reply,
    plan_pr_threads_resolve,
    plan_pr_threads_resolve_all,
    plan_pr_threads_unresolve,
    plan_pr_title_labels,
    plan_pr_view,
    pr_close_args,
    pr_comment_args,
    pr_create_args,
    pr_diff_args,
    pr_edit_args,
    pr_list_args,
    pr_status_args,
    pr_view_args,
    pr_view_payload_args,
)
from devops_cli.github.rate_limiter import run_gh
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    print_error,
    print_info,
    print_success,
    print_table,
    print_warning,
    write_stdout,
    write_stream,
)
from devops_cli.output.serialization import TableJsonFormat, emit_serialized
from devops_cli.roadmap import pull_labels
from devops_cli.roadmap.pull_status import set_delivered_status
from devops_cli.roadmap.stores.github_store import issue_args

if TYPE_CHECKING:
    from devops_cli.roadmap.implement.implement_pull import Draft


class MonitorFormat(StrEnum):
    """Supported output formats for `devops pr monitor`."""

    TABLE = "table"
    JSON = "json"
    YAML = "yaml"
    MARKDOWN = "markdown"


class DescribeFormat(StrEnum):
    """Supported output formats for `devops pr describe`."""

    PLAIN = "plain"
    JSON = "json"


logger = logging.getLogger(__name__)

app = new_typer(
    help=HELP.pr.app,
    no_args_is_help=True,
)


def _require_gh_cli() -> None:
    if not check_binary(CONST_GH_CLI):
        print_error(MESSAGES.pr.gh_cli_required, prefix=False)
        raise typer.Exit(1)


# =============================================================================
# Command: devops pr list
# =============================================================================


def _format_pr_list_row(pr: dict[str, Any]) -> list[str]:
    """Format single PR dict (GraphQL or REST) into table row values."""
    number = str(pr.get("number", ""))
    title = str(pr.get("title", ""))
    head = str(pr.get("headRefName") or pr.get("head", {}).get("ref", ""))
    base = str(pr.get("baseRefName") or pr.get("base", {}).get("ref", ""))
    author_data = pr.get("author") or pr.get("user", {})
    if isinstance(author_data, dict):
        author = author_data.get("login", "")
    else:
        author = str(author_data)
    updated = str(pr.get("updatedAt") or pr.get("updated_at", ""))[:10]
    url = str(pr.get("url") or pr.get("html_url", ""))
    return [f"#{number}", title, head, base, author, updated, url]


def _render_pr_table(prs: list[dict[str, Any]], state: str) -> None:
    """Render list of PRs as a formatted table."""
    if not prs:
        print_warning(MESSAGES.pr.no_prs_found, prefix=False)
        return

    rows = [_format_pr_list_row(pr) for pr in prs]
    print_table(
        title=MESSAGES.pr.list_title.format(state=state),
        columns=[
            ("#", "right"),
            ("Title", "bold"),
            ("Branch", "accent"),
            ("Base", "accent"),
            ("Author", "muted"),
            ("Updated", "muted"),
            "URL",
        ],
        rows=rows,
    )


def _checkout() -> Path:
    """The root of the repository that holds the working directory, which the command reads here
    and nowhere else (#2127)."""
    from devops_cli.core.repo import find_repo_root

    return find_repo_root(Path.cwd())


def _target_repo(repo: str | None) -> str | None:
    """The repository: `--repo`, or the origin of the repository that holds the working
    directory."""
    from devops_cli.core.repo import get_repo_origin_name

    return repo or get_repo_origin_name(_checkout())


def _filter_fallback_prs(raw_prs: Any, state: str, limit: int) -> list[dict[str, Any]] | None:
    """Filter and slice pull requests from REST API response."""
    if not isinstance(raw_prs, list):
        return None
    prs: list[dict[str, Any]] = [p for p in raw_prs if isinstance(p, dict)]
    if state == "merged":
        prs = [p for p in prs if p.get("merged_at") is not None]
    return prs[:limit]


def _render_pr_list_fallback(state: str, limit: int, repo: str | None = None) -> bool:
    """Fallback to REST API GET /pulls when gh pr list fails (e.g. GraphQL rate limits)."""
    target = _target_repo(repo)
    if not target or "/" not in target:
        return False
    owner, repo_name = target.split("/", 1)
    api_state = CONST_PR_API_STATE_MAP.get(state, "open")
    fetch_limit = min(max(limit * 2, 50), 100) if state == "merged" else limit
    res = run_gh(
        [
            CONST_GH_CLI,
            "api",
            f"repos/{owner}/{repo_name}/pulls?state={api_state}&per_page={fetch_limit}",
        ],
        check=False,
    )
    if res.returncode != 0 or not res.stdout.strip():
        return False
    try:
        filtered = _filter_fallback_prs(json.loads(res.stdout), state, limit)
        if filtered is not None:
            _render_pr_table(filtered, state)
            return True
    except json.JSONDecodeError:
        pass
    return False


def _echo_masked(text: str, *, err: bool = False) -> None:
    """Emit stdout or stderr from `gh` after masking secret tokens."""
    from devops_cli.security.sanitizer import mask_secrets

    masked = mask_secrets(text.rstrip())
    if err:
        print_error(masked, prefix=False)
    else:
        typer.echo(masked)


@app.command("list")
@dry_run_class("request-plan")
def list_prs(
    state: Annotated[
        str,
        typer.Option("--state", "-s", help=HELP.pr.state_filter),
    ] = DEFAULT_PR_STATE,
    limit: Annotated[
        int,
        typer.Option("--limit", "-L", min=1, help=HELP.options.limit),
    ] = DEFAULT_PR_LIMIT,
    author: Annotated[
        str | None,
        typer.Option("--author", "-A", help="Filter pull requests by author login."),
    ] = None,
    assignee: Annotated[
        str | None,
        typer.Option("--assignee", "-a", help="Filter pull requests by assignee login."),
    ] = None,
    label: Annotated[
        list[str] | None,
        typer.Option("--label", "-l", help="Filter pull requests by label."),
    ] = None,
    draft: Annotated[
        bool,
        typer.Option("--draft", "-d", help="Filter by draft pull requests."),
    ] = False,
    app: Annotated[
        str | None,
        typer.Option("--app", help="Filter pull requests by GitHub App author."),
    ] = None,
    search: Annotated[
        str | None,
        typer.Option("--search", "-S", help=HELP.pr.list_search),
    ] = None,
    head: Annotated[
        str | None,
        typer.Option("--head", "-H", help=HELP.pr.list_head),
    ] = None,
    base: Annotated[
        str | None,
        typer.Option("--base", "-B", help=HELP.pr.list_base),
    ] = None,
    json_fields: Annotated[
        str | None,
        typer.Option("--json", help=HELP.pr.json_fields),
    ] = None,
    jq_expr: Annotated[
        str | None,
        typer.Option("--jq", "-q", help=HELP.pr.jq_filter),
    ] = None,
    template: Annotated[
        str | None,
        typer.Option("--template", "-t", help="Format JSON output using a Go template."),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List pull requests with base targeting and review status."""
    if dry_run or is_dry_run():
        plan = plan_pr_list(
            state,
            limit,
            repo,
            author=author,
            assignee=assignee,
            label=label,
            draft=draft,
            app=app,
            search=search,
            head=head,
            base=base,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
        )
        render_request_plan("Planned requests for devops pr list:", plan)
        return
    _require_gh_cli()
    cmd = pr_list_args(
        state,
        limit,
        repo,
        author=author,
        assignee=assignee,
        label=label,
        draft=draft,
        app=app,
        search=search,
        head=head,
        base=base,
        json_fields=json_fields,
        jq_expr=jq_expr,
        template=template,
    )

    res = run_gh(cmd, check=False)
    raw_output = json_fields is not None or jq_expr is not None or template is not None
    if res.returncode != 0:
        if raw_output:
            if res.stderr:
                _echo_masked(res.stderr, err=True)
            raise typer.Exit(res.returncode)
        if _render_pr_list_fallback(state, limit, repo):
            return
        print_error(f"Failed to list PRs: {res.stderr}", prefix=False)
        raise typer.Exit(res.returncode)

    if raw_output:
        if res.stdout:
            _echo_masked(res.stdout)
        return

    try:
        prs = json.loads(res.stdout) if res.stdout.strip() else []
    except json.JSONDecodeError:
        prs = []

    _render_pr_table(prs, state)


# =============================================================================
# PR REST API Fallback Helpers
# =============================================================================


def _split_target_repo(repo: str | None) -> tuple[str, str]:
    """The owner and name of `repo`, or of the checkout's origin; empty when neither names one."""
    target = _target_repo(repo)
    if not target or "/" not in target:
        return "", ""
    owner, repo_name = target.split("/", 1)
    return owner, repo_name


def _shown_pr(number: int, repo: str | None = None) -> dict[str, Any]:
    """Pull request `number` as `fetch_pr_details` reads it, for the commands that show what they
    can without it (`pr view`, `pr checks`, `pr update`): empty when it cannot be read."""
    owner, repo_name = _split_target_repo(repo)
    if not owner:
        return {}
    try:
        return fetch_pr_details(owner, repo_name, number, runner=run_gh)
    except GitHubOperationError as exc:
        logger.debug("PR #%s could not be read: %s", number, exc)
        return {}


def _render_pr_view_fallback(number: int, repo: str | None = None) -> bool:
    """Render PR details via REST API when gh pr view fails or hits rate limits."""
    pr = _shown_pr(number, repo)
    if not pr:
        return False
    title = str(pr.get("title", ""))
    state = str(pr.get("state", "open")).upper()
    draft = " [status.warn](Draft)[/status.warn]" if pr.get("draft") else ""
    head = str(pr.get("head", {}).get("ref", ""))
    base = str(pr.get("base", {}).get("ref", ""))
    user_data = pr.get("user", {})
    author = user_data.get("login", "") if isinstance(user_data, dict) else str(user_data)
    url = str(pr.get("html_url", ""))
    body = str(pr.get("body") or "").strip()

    print_table(
        title=f"Pull Request #{number}: {title}",
        columns=["Property", "Value"],
        rows=[
            ["Status", f"{state}{draft}"],
            ["Author", author],
            ["Branch", f"{head} -> {base}"],
            ["URL", url],
        ],
    )
    if body:
        from devops_cli.output import write_stream
        from devops_cli.security.sanitizer import mask_secrets

        write_stream(f"\nDescription:\n{mask_secrets(body)}\n\n")
    return True


def _format_bucket_badge(bucket: Any) -> str:
    """Format check bucket with color coding."""
    val = bucket.value if hasattr(bucket, "value") else str(bucket)
    if val == "pass":
        return "[status.ok]✓ pass[/status.ok]"
    if val == "skipping":
        return "[muted]– skipping[/muted]"
    if val == "pending":
        return "[status.warn]● pending[/status.warn]"
    if val == "cancel":
        return "[bold][accent]⊘ cancel[/accent][/bold]"
    if val == "fail":
        return "[status.error]✗ fail[/status.error]"
    return "[status.error]? unread[/status.error]"


def _render_check_verdict_table(number: int, verdict: Any) -> None:
    """Render check verdict table using Rich print_table."""
    from devops_cli.security.sanitizer import mask_secrets

    if not verdict.items:
        if verdict.unread_reason:
            print_error(
                f"Failed to read checks for PR #{number}: {mask_secrets(verdict.unread_reason)}"
            )
        else:
            print_info(f"No check runs found for PR #{number}.")
        return

    rows = [
        [
            mask_secrets(item.name),
            _format_bucket_badge(item.bucket),
            mask_secrets(item.link),
        ]
        for item in verdict.items
    ]
    print_table(
        title=f"CI Quality Gate Checks (PR #{number})",
        columns=["Check", "Result", "Link"],
        rows=rows,
    )


# =============================================================================
# Command: devops pr view
# =============================================================================


@app.command("view")
@dry_run_class("request-plan")
def view_pr(
    number: Annotated[int, typer.Argument(help=HELP.pr.number)],
    comments: Annotated[
        bool,
        typer.Option("--comments", "-c", help=HELP.pr.view_comments),
    ] = False,
    json_fields: Annotated[
        str | None,
        typer.Option("--json", help=HELP.pr.json_fields),
    ] = None,
    jq_expr: Annotated[
        str | None,
        typer.Option("--jq", "-q", help=HELP.pr.jq_filter),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """View details of a pull request."""
    if dry_run or is_dry_run():
        plan = plan_pr_view(
            number,
            repo,
            comments=comments,
            json_fields=json_fields,
            jq_expr=jq_expr,
        )
        render_request_plan("Planned requests for devops pr view:", plan)
        return
    _require_gh_cli()
    cmd = pr_view_args(
        number,
        repo,
        comments=comments,
        json_fields=json_fields,
        jq_expr=jq_expr,
    )
    res = run_gh(cmd, check=False)
    if res.stdout:
        _echo_masked(res.stdout)
    if res.returncode != 0:
        raw_output = json_fields is not None or jq_expr is not None
        if not raw_output and _render_pr_view_fallback(number, repo):
            return
        if raw_output and res.stderr:
            _echo_masked(res.stderr, err=True)
        raise typer.Exit(res.returncode)


@app.command("status", help=HELP.pr.status)
@dry_run_class("request-plan")
def status_pr(
    json_fields: Annotated[
        str | None,
        typer.Option("--json", help=HELP.pr.json_fields),
    ] = None,
    jq_expr: Annotated[
        str | None,
        typer.Option("--jq", "-q", help=HELP.pr.jq_filter),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Show status of relevant pull requests."""
    if dry_run or is_dry_run():
        plan = plan_pr_status(repo, json_fields=json_fields, jq_expr=jq_expr)
        render_request_plan("Planned requests for devops pr status:", plan)
        return
    _require_gh_cli()
    cmd = pr_status_args(repo, json_fields=json_fields, jq_expr=jq_expr)
    res = run_gh(cmd, check=False)
    if res.stdout:
        _echo_masked(res.stdout)
    if res.returncode != 0:
        if res.stderr:
            _echo_masked(res.stderr, err=True)
        raise typer.Exit(res.returncode)


# =============================================================================
# Command: devops pr checks
# =============================================================================


@app.command("checks")
@dry_run_class("request-plan")
def pr_checks(
    number: Annotated[int, typer.Argument(help=HELP.pr.number)],
    json_fields: Annotated[
        str | None,
        typer.Option("--json", help=HELP.pr.json_fields),
    ] = None,
    jq_expr: Annotated[
        str | None,
        typer.Option("--jq", "-q", help=HELP.pr.jq_filter),
    ] = None,
    template: Annotated[
        str | None,
        typer.Option("--template", "-t", help="Format JSON output using a Go template."),
    ] = None,
    required: Annotated[
        bool,
        typer.Option("--required", help="Only show checks that are required."),
    ] = False,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Check remote CI quality gate status on a pull request."""
    if dry_run or is_dry_run():
        plan = plan_pr_checks(
            number,
            repo,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
            required=required,
        )
        render_request_plan("Planned requests for devops pr checks:", plan)
        return
    _require_gh_cli()
    if json_fields is not None or jq_expr is not None or template is not None:
        from devops_cli.github.check_verdict import (
            is_passthrough_checks_verdict,
            pr_checks_args,
        )

        cmd = pr_checks_args(
            number,
            repo,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
            required=required,
        )
        res = run_gh(cmd, check=False)
        if res.returncode != 0:
            if res.stdout:
                _echo_masked(res.stdout)
            if res.stderr:
                _echo_masked(res.stderr, err=True)
            if is_passthrough_checks_verdict(res.returncode, res.stdout or "", res.stderr or ""):
                raise VerdictExit(res.returncode)
            raise typer.Exit(res.returncode)
        if res.stdout:
            _echo_masked(res.stdout)
        return
    verdict = read_pr_checks(number, repo, required=required, runner=run_gh)
    _render_check_verdict_table(number, verdict)
    if verdict.exit_code != 0:
        raise VerdictExit(verdict.exit_code)


# =============================================================================
# Command: devops pr evidence
# =============================================================================


@app.command("evidence", help=HELP.pr.evidence)
@dry_run_class("request-plan")
def evidence_pr(
    number: Annotated[int, typer.Argument(min=1, help=HELP.pr.number)],
    attribution: Annotated[
        list[str] | None, typer.Option("--attribution", help=HELP.pr.evidence_attribution)
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Write the check results of the head commit of a pull request as its one evidence comment.

    The head commit is the one that the pull request reports. The command takes no text of its
    own: the table, the links and the skipped checks all come from the check runs that GitHub
    returns. It updates its comment when one exists, never posts a second one, and posts nothing
    when it cannot read the checks."""
    if dry_run or is_dry_run():
        render_request_plan(MESSAGES.pr.evidence_dry_run_heading, plan_pr_evidence(number, repo))
        return
    from devops_cli.github.pr_evidence import EvidenceAction, publish_pr_evidence
    from devops_cli.github.session import get_github_session

    target = _target_repo(repo)
    if not target or "/" not in target:
        print_error(MESSAGES.pr.describe_no_repo, safe=True, to_stderr=True)
        raise typer.Exit(1)
    try:
        outcome = publish_pr_evidence(
            get_github_session(), target, number, attribution=attribution or ()
        )
    except GitHubOperationError as exc:
        print_error(str(exc), safe=True, to_stderr=True)
        raise typer.Exit(1) from exc
    said = (
        MESSAGES.pr.evidence_created
        if outcome.action == EvidenceAction.CREATED
        else MESSAGES.pr.evidence_updated
    )
    print_success(said.format(number=number))


# =============================================================================
# Command: devops pr monitor (alias: wait)
# =============================================================================


def _render_monitor_summary(status: Any) -> None:
    """Render structured checks summary table."""
    if not status.checks:
        return
    rows = [[c.name, _format_bucket_badge(c.bucket), c.link] for c in status.checks]
    print_table(
        title=f"CI Quality Gate Checks (PR #{status.number})",
        columns=["Check", "Result", "Link"],
        rows=rows,
    )


def _render_unresolved_threads_summary(threads: list[Any]) -> None:
    """Render table of unresolved review discussion threads."""
    from devops_cli.security.sanitizer import mask_secrets

    rows = []
    for t in threads:
        author = t.comments[0].author if t.comments else "unknown"
        loc = f"{t.path}:{t.line}" if t.line else t.path
        body = mask_secrets(t.comments[0].body) if t.comments else ""
        first_comment = (body[:60] + "...") if len(body) > 60 else body
        first_comment = first_comment.replace("\n", " ")
        rows.append([t.id, loc, author, first_comment])
    print_table(
        title="Unresolved Review Discussion Threads",
        columns=["Thread ID", "Location", "Reviewer", "Comment"],
        rows=rows,
    )


def _report_terminal_monitor_result(result: PRMonitorResult) -> None:
    """Report a pull request that merged or closed while the monitor waited, with no check count
    and no ready line, and exit with its verdict code (#2530, #9220)."""
    if result.status.merged:
        print_success(result.message)
    else:
        print_error(result.message, safe=True)
    raise VerdictExit(result.exit_code)


def _handle_monitor_exit(result: PRMonitorResult, pr_number: int) -> None:
    """Print every blocker the monitor found, with the hint for each kind, and exit with its
    verdict code: 1 for a failed or unread check, 2 for any other blocker, 3 on the timeout."""
    status = result.status
    if result.exit_code == 3:
        print_error(result.message, safe=True)
        raise VerdictExit(3)
    for blocker in status.blockers:
        print_error(blocker, prefix=False, safe=True)
    if status.unresolved_threads:
        _render_unresolved_threads_summary(status.unresolved_threads)
        print_warning(
            "Remediate issues with test-first fixes, reply in-thread via:\n"
            '  devops pr threads reply <thread_id> "<reply>"\n'
            "and resolve via:\n"
            "  devops pr threads resolve <thread_id>"
        )
    if status.checks_failed:
        print_warning(MESSAGES.pr.failed_check_log_hint.format(run_id="<run_id>"))
    elif status.is_draft:
        print_warning(
            f"PR #{pr_number} is still a draft. Mark it ready with 'devops pr ready {pr_number}'."
        )
    raise VerdictExit(result.exit_code)


def _sanitize_threads_for_output(status_dict: dict[str, Any]) -> dict[str, Any]:
    """Apply secret masking to review comment bodies in status dictionary."""
    from devops_cli.security.sanitizer import mask_secrets

    for thread in status_dict.get("unresolved_threads", []):
        for comment in thread.get("comments", []):
            if "body" in comment and isinstance(comment["body"], str):
                comment["body"] = mask_secrets(comment["body"])
    return status_dict


def _format_markdown_threads_section(threads: list[Any]) -> list[str]:
    """Format markdown section for unresolved threads."""
    from devops_cli.security.sanitizer import mask_secrets

    lines = [
        "",
        "## Unresolved Discussion Threads",
        "",
        "| Thread ID | Location | Reviewer | Comment |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for t in threads:
        auth = t.comments[0].author if t.comments else "unknown"
        loc = f"{t.path}:{t.line}" if t.line else t.path
        body = mask_secrets(t.comments[0].body) if t.comments else ""
        clean_b = body.replace("\n", " ")
        short_b = (clean_b[:60] + "...") if len(clean_b) > 60 else clean_b
        lines.append(f"| `{t.id}` | {loc} | {auth} | {short_b} |")
    return lines


def _monitor_state_label(result: PRMonitorResult) -> str:
    """The state line of the markdown summary: a terminal pull request is merged or closed, and
    only a pull request that can still merge is ready for merging (#2530)."""
    if result.status.merged:
        return "merged"
    if result.status.state == "closed":
        return "closed"
    return "Ready for Merging" if result.success else "Action Required"


def _format_markdown_monitor_summary(result: Any, pr_number: int) -> str:
    """Format markdown output representation for PR monitoring."""
    md_lines = [
        f"# PR #{pr_number} Monitoring Status",
        "",
        f"**State**: {_monitor_state_label(result)}",
        f"**Exit Code**: {result.exit_code}",
        f"**Message**: {result.message}",
        "",
        "## CI Quality Gate Checks",
        "",
        "| Check | Workflow | Status | URL |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for c in result.status.checks:
        md_lines.append(f"| {c.name} | {c.workflow or '-'} | {c.bucket.value} | {c.link} |")
    if result.status.unresolved_threads:
        md_lines.extend(_format_markdown_threads_section(result.status.unresolved_threads))
    return "\n".join(md_lines)


def _validate_monitor_args(
    output_format: str, interval: int, timeout: int, target_repo: str | None
) -> tuple[str, str]:
    """Validate arguments and parse target repo into owner and repo name."""
    valid_formats = {"table", "json", "yaml", "markdown"}
    if output_format not in valid_formats:
        print_error(
            f"Unsupported format: '{output_format}'. Supported formats: {', '.join(sorted(valid_formats))}."
        )
        raise typer.Exit(1)
    if interval < 1:
        print_error("Polling interval must be at least 1 second.")
        raise typer.Exit(1)
    if timeout < 1:
        print_error("Timeout must be at least 1 second.")
        raise typer.Exit(1)
    if not target_repo or "/" not in target_repo:
        print_error("Target repository must be in OWNER/REPO format.")
        raise typer.Exit(1)
    parts = target_repo.split("/", 1)
    return parts[0], parts[1]


def _resolve_monitor_pr_number(number: int | None, owner: str, repo_name: str) -> int:
    """Resolve pull request number or discover from branch."""
    if number is not None:
        return number
    from devops_cli.github.pr_monitor import resolve_branch_pr_number

    return resolve_branch_pr_number(owner=owner, repo=repo_name)


def _emit_structured_monitor_result(output_format: str, result: Any, pr_number: int) -> None:
    """Emit structured output for json, yaml, or markdown formats and exit if failing."""
    from devops_cli.output import print as print_out

    sanitized_payload = {
        "success": result.success,
        "exit_code": result.exit_code,
        "message": result.message,
        "status": _sanitize_threads_for_output(result.status.model_dump(mode="json")),
    }
    if output_format == "json":
        print_out(json.dumps(sanitized_payload, indent=2))
    elif output_format == "yaml":
        import yaml

        print_out(yaml.safe_dump(sanitized_payload, sort_keys=False))
    elif output_format == "markdown":
        print_out(_format_markdown_monitor_summary(result, pr_number))

    if result.exit_code != 0:
        raise VerdictExit(result.exit_code)


def _handle_monitor_dry_run(
    number: int | None,
    interval: int,
    timeout: int,
    require_reviews: bool,
    repo: str | None,
    output_format: str,
) -> None:
    """Emit dry-run plan or structured JSON for pr monitor and wait."""
    target_repo = _target_repo(repo)
    plan = plan_pr_monitor(
        number,
        interval=interval,
        timeout=timeout,
        require_reviews=require_reviews,
        repo=target_repo,
    )
    if output_format.lower() == "json":
        from devops_cli.output import print as print_out

        payload = {
            "dry_run": True,
            "success": True,
            "exit_code": 0,
            "message": "Dry-run monitor requests",
            "requests": [dataclasses.asdict(req) for req in plan],
        }
        print_out(json.dumps(payload, indent=2))
        return
    render_request_plan("Planned requests for devops pr monitor:", plan)


@app.command("monitor")
@dry_run_class("request-plan")
def monitor_pr_command(
    number: Annotated[
        int | None,
        typer.Argument(help=HELP.pr.number),
    ] = None,
    interval: Annotated[
        int,
        typer.Option("--interval", "-i", min=1, help=HELP.pr.monitor_interval),
    ] = 60,
    timeout: Annotated[
        int,
        typer.Option("--timeout", "-t", min=1, help=HELP.pr.monitor_timeout),
    ] = DEFAULT_PR_MONITOR_TIMEOUT_SECONDS,
    settle_timeout: Annotated[
        int,
        typer.Option("--settle-timeout", "-s", min=0, help=HELP.pr.settle_timeout),
    ] = 60,
    require_reviews: Annotated[
        bool,
        typer.Option("--require-reviews/--no-require-reviews", help=HELP.pr.require_reviews),
    ] = True,
    allow_draft: Annotated[
        bool,
        typer.Option("--allow-draft", help=HELP.pr.readiness_allow_draft),
    ] = False,
    output_format: Annotated[
        MonitorFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = MonitorFormat.TABLE,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Wait until the checks of a PR settle, then name every blocker of its merge.

    While a check runs or a Copilot review is active, it waits. Then it reports the blockers of
    the merge-readiness verdict and of its review gate (requested changes, Copilot's review, an
    approval of the head with --require-reviews). It names a required code scanning tool that
    holds no result on the head, with the fix, and it names the review approval only when the
    rules of the base branch require one. A merged or closed PR stops the wait at once. Exit 0:
    ready, or merged; 1: a check failed or could not be read; 2: another blocker, or closed
    without a merge; 3: the timeout passed first.
    """
    if dry_run or is_dry_run():
        _handle_monitor_dry_run(number, interval, timeout, require_reviews, repo, output_format)
        return
    _require_gh_cli()
    from devops_cli.github.pr_monitor import monitor_pr

    target_repo = _target_repo(repo)
    owner, repo_name = _validate_monitor_args(output_format, interval, timeout, target_repo)
    pr_number = _resolve_monitor_pr_number(number, owner, repo_name)

    if output_format == "table":
        print_info(MESSAGES.pr.monitoring_pr.format(number=pr_number))

    last_reported = -1

    def _status_cb(st: Any, elapsed: int) -> None:
        nonlocal last_reported
        if st.terminal:
            return
        if st.completed_checks != last_reported:
            last_reported = st.completed_checks
            copilot_info = (
                f" | Copilot: {st.copilot_status.state}"
                if st.copilot_status.is_active or st.copilot_status.state != "idle"
                else ""
            )
            print_info(
                f"[{elapsed}s] Checks: {st.successful_checks}/{st.total_checks} passed "
                f"({st.completed_checks}/{st.total_checks} done){copilot_info}"
            )

    result = monitor_pr(
        owner=owner,
        repo=repo_name,
        pr_number=pr_number,
        timeout=timeout,
        interval=interval,
        settle_timeout=settle_timeout,
        require_reviews=require_reviews,
        allow_draft=allow_draft,
        status_callback=_status_cb if output_format == "table" else None,
    )

    if output_format in {"json", "yaml", "markdown"}:
        _emit_structured_monitor_result(output_format, result, pr_number)
        return

    if result.status.terminal:
        _report_terminal_monitor_result(result)

    _render_monitor_summary(result.status)

    if result.exit_code == 0:
        print_success(MESSAGES.pr.pr_ready_success.format(number=pr_number))
        return

    _handle_monitor_exit(result, pr_number)


# =============================================================================
# Command: devops pr edit
# =============================================================================


def _resolve_body_input(body: str | None, body_file: TextIO | None) -> str | None:
    """Resolve PR body text from `--body` or `--body-file` (stdin `-`), refusing both."""
    if body is not None and body_file is not None:
        raise typer.BadParameter(
            "Cannot pass both --body and --body-file.",
            param_hint="'--body' / '--body-file'",
        )
    if body_file is not None:
        return body_file.read()
    return body


@app.command("edit")
@dry_run_class("request-plan")
def edit_pr(
    number: Annotated[int, typer.Argument(help=HELP.pr.number)],
    base: Annotated[
        str | None,
        typer.Option("--base", "-B", help=HELP.pr.edit_base),
    ] = None,
    title: Annotated[
        str | None,
        typer.Option("--title", "-t", help=HELP.pr.edit_title),
    ] = None,
    body: Annotated[
        str | None,
        typer.Option("--body", "-b", help=HELP.pr.edit_body),
    ] = None,
    body_file: Annotated[
        typer.FileText | None,
        typer.Option("--body-file", "-F", help=HELP.pr.body_file),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    milestone: Annotated[
        str | None,
        typer.Option("--milestone", "-m", help=HELP.pr.edit_milestone),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Edit pull request base branch, title, body, or milestone."""
    resolved_body = _resolve_body_input(body, body_file)
    if dry_run or is_dry_run():
        plan = plan_pr_edit(
            number,
            base=base,
            title=title,
            body=resolved_body,
            repo=repo,
            milestone=milestone,
        )
        render_request_plan("Planned requests for devops pr edit:", plan)
        return
    _require_gh_cli()
    if not any([title, resolved_body, base, milestone]):
        print_warning(
            "No changes specified. Use --title, --body, --body-file, --base, or --milestone."
        )
        return
    cmd = pr_edit_args(number, base, title, resolved_body, repo, milestone)
    res = run_gh(cmd, check=False)
    if res.returncode != 0:
        from devops_cli.security.sanitizer import mask_secrets

        detail = mask_secrets((res.stderr or res.stdout or "").strip()[:512])
        if detail:
            print_error(detail, safe=True)
        raise typer.Exit(res.returncode)
    print_success(f"Successfully updated PR #{number}")


# =============================================================================
# Command: devops pr create
# =============================================================================


def _detect_current_branch() -> str | None:
    res = run_subprocess(
        ["git", "branch", "--show-current"], check=False, quiet=True, local_read=True
    )
    return res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else None


def _report_create_failure(res: Any, target_base: str | None) -> None:
    """Explain why a pull request could not be created.

    `run_gh` captures the GitHub CLI's output, so without this a failure printed nothing: the
    command exited non-zero with no message, and a base branch that did not exist was not named.
    """
    from devops_cli.security.sanitizer import mask_secrets

    detail = mask_secrets((res.stderr or res.stdout or "").strip()[:512])
    target = target_base or MESSAGES.pr.create_default_base
    print_error(
        f"Could not create the pull request against base '{target}'."
        + (f"\n{detail}" if detail else ""),
        safe=True,
    )
    if detail and "must first push" in detail:
        print_info("Push the branch first: git push -u origin HEAD")


def _status_recorded(repo: str | None, number: int, status: str, state: str) -> bool:
    """Set `status` on the item that pull request `number` closes. A failure prints an error that
    names the pull request, which is already `state`, so the caller knows only the Status is
    missing, and returns False."""
    target = _target_repo(repo)
    if not target or "/" not in target:
        return True
    try:
        set_delivered_status(target, number, status)
    except GitHubOperationError as exc:
        print_error(
            MESSAGES.pr.status_not_set.format(number=number, state=state, error=exc), safe=True
        )
        return False
    return True


def _record_status(repo: str | None, number: int, status: str, state: str) -> None:
    """Set `status` as `_status_recorded` does, and exit 1 when it could not."""
    if not _status_recorded(repo, number, status, state):
        raise typer.Exit(1)


def _labels_recorded(
    repo: str | None,
    number: int,
    title: str,
    base: str | None,
    *,
    head: str | None = None,
) -> bool:
    """Add the labels that `title` gives to pull request `number` (#2748), as declared in the
    labels file on `base` (and `head` when `--repo` and `--head` are both set, #6469). A failure
    prints an error that names the pull request, which stays open, and the labels, and returns
    False."""
    target = _target_repo(repo)
    if not target or "/" not in target:
        return True
    from devops_cli.roadmap.stores.store import get_roadmap_store

    store = get_roadmap_store(target)
    try:
        given = pull_labels.read_title_labels(
            store, title, ref=base, head=head if repo is not None else None
        )
        pull_labels.add_pull_labels(store, number, given.labels)
    except GitHubOperationError as exc:
        print_error(
            MESSAGES.pr.labels_not_set.format(repo=target, number=number, error=exc), safe=True
        )
        return False
    return True


def _plan_title_labels(
    repo: str | None,
    title: str,
    base: str | None,
    *,
    head: str | None = None,
) -> None:
    """Print the requests that a real `devops pr create` would send to label the new pull request:
    the read of the labels file, then one label request for each label the title asks for. The
    number of the pull request is a placeholder. Nothing is read or sent."""
    target = _target_repo(repo)
    if not target or "/" not in target:
        return
    plan = plan_pr_title_labels(target, title, base=base, head=head if repo is not None else None)
    if not plan:
        return
    render_request_plan(
        MESSAGES.pr.labels_dry_run_heading, plan, (MESSAGES.dry_run.placeholders_note,)
    )


def _created_status_recorded(repo: str | None, number: int) -> bool:
    """Set In Progress on the item that the new pull request closes, waiting for its link (#5112).

    GitHub links the issue a pull request closes a moment after it opens, so the read that follows
    the create can return no issue. It retries that read for a bounded time, then warns that it
    found no closing issue and leaves the pull request open.
    """
    target = _target_repo(repo)
    if not target or "/" not in target:
        return True
    try:
        closed = poll(
            lambda: set_delivered_status(target, number, CONST_ROADMAP_STATUS_IN_PROGRESS),
            lambda closing: closing is not None,
            interval=DEFAULT_PR_CREATE_CLOSING_POLL_INTERVAL_SECONDS,
            attempts=DEFAULT_PR_CREATE_CLOSING_POLL_ATTEMPTS,
            on_timeout=lambda last: last,
        )
    except GitHubOperationError as exc:
        print_error(
            MESSAGES.pr.status_not_set.format(number=number, state="open", error=exc),
            safe=True,
        )
        return False
    if closed is None:
        print_warning(MESSAGES.pr.status_no_closing_issue.format(number=number))
    return True


def _finish_created_pr(
    repo: str | None,
    number: int,
    title: str,
    base: str | None,
    *,
    head: str | None = None,
) -> None:
    """Set the Status of the item that the new pull request closes, and give the pull request the
    labels of its title. Each step runs when the other fails. The command exits 1 if either failed,
    and the pull request stays open."""
    status_set = _created_status_recorded(repo, number)
    labels_set = _labels_recorded(repo, number, title, base, head=head)
    if not (status_set and labels_set):
        raise typer.Exit(1)


def _offline_openspec(repo: str | None) -> bool:
    """Whether a dry run, which reads nothing of GitHub, checks a plan body with the rules of
    OpenSpec: the checkout holds `openspec/config.yaml` and `--repo` names no other repository. The
    dry run cannot read the rules of another repository, so it does not check its body."""
    return repo is None and (_checkout() / CONST_OPENSPEC_CONFIG_PATH).is_file()


def _plan_body_checked(
    title: str, body: str, repo: str | None, base: str | None, *, offline: bool
) -> None:
    """Refuse a plan pull request whose body breaks the plan form of `pull_form` (#3314): print
    every problem to stderr and exit 1, before anything is opened. The rules apply only where the
    base branch holds `openspec/config.yaml` (#3767). `offline` skips that read, so a dry run makes
    no request, and takes the switch from `_offline_openspec`. Another pull request passes: the
    check `Semantic PR title` judges its title (#8045)."""
    from devops_cli.roadmap.grounding import plan_issue
    from devops_cli.roadmap.pull_form import plan_body_problems

    planned = plan_issue(title)
    if planned is None:
        return
    openspec = _offline_openspec(repo) if offline else True
    target = None if offline else _target_repo(repo)
    if target and "/" in target:
        from devops_cli.openspec.project import repository_uses_openspec
        from devops_cli.roadmap.stores.store import get_roadmap_store

        try:
            openspec = repository_uses_openspec(get_roadmap_store(target), ref=base)
        except GitHubOperationError as exc:
            print_error(str(exc), safe=True, to_stderr=True)
            raise typer.Exit(1) from exc
    if openspec and (problems := plan_body_problems(body, planned)):
        listed = "\n".join(f"- {problem}" for problem in problems)
        print_error(MESSAGES.pr.form_refused.format(problems=listed), safe=True, to_stderr=True)
        raise typer.Exit(1)


def _plan_describe(repo: str, issue: int) -> None:
    """Print the request that `devops pr describe` makes: the read of the issue. Nothing is read
    or sent."""
    plan = [
        PlannedRequest(
            method="GET",
            target=f"repos/{repo}/issues/{issue}",
            argv=(CONST_GH_CLI, *issue_args(repo, issue)),
        )
    ]
    render_request_plan(MESSAGES.pr.describe_dry_run_heading, plan)


def _resolve_describe_issue(ctx: typer.Context, issue: int | None) -> int:
    """Resolve explicit `issue`, or infer `<issue>` from the active `<type>/<issue>-<slug>` branch."""
    if issue is not None:
        return issue
    inferred = issue_of_branch(_detect_current_branch())
    if inferred is None:
        param = next(
            (p for p in ctx.command.params if p.name == "issue" and isinstance(p, _TyperParameter)),
            None,
        )
        raise MissingParameter(
            ctx=ctx,
            param=param,
            param_hint="'issue'",
            param_type="argument",
        )
    write_stream(
        f"{MESSAGES.pr.describe_issue_from_branch.format(issue=inferred)}\n",
        stream="stderr",
    )
    return inferred


@app.command("describe", help=HELP.pr.describe)
@dry_run_class("request-plan")
def describe_pr(
    ctx: typer.Context,
    summary: Annotated[str, typer.Option("--summary", "-s", help=HELP.pr.describe_summary)],
    issue: Annotated[int | None, typer.Argument(min=1, help=HELP.pr.describe_issue)] = None,
    why: Annotated[str | None, typer.Option("--why", help=HELP.pr.describe_why)] = None,
    attribution: Annotated[
        list[str] | None, typer.Option("--attribution", help=HELP.pr.describe_attribution)
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    output_format: Annotated[
        DescribeFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = DescribeFormat.PLAIN,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Build the title and the body of the pull request that delivers an issue. It cuts no text: a
    summary that gives a title over 72 characters is refused."""
    from datetime import date

    from devops_cli.roadmap.pull_describe import describe_pull
    from devops_cli.roadmap.stores.store import get_roadmap_store

    resolved_issue = _resolve_describe_issue(ctx, issue)
    target = _target_repo(repo)
    if not target or "/" not in target:
        print_error(MESSAGES.pr.describe_no_repo, safe=True, to_stderr=True)
        raise typer.Exit(1)
    if dry_run or is_dry_run():
        _plan_describe(target, resolved_issue)
        return
    today = date.today()
    try:
        described = describe_pull(
            get_roadmap_store(target),
            repo=target,
            root=_checkout(),
            issue=resolved_issue,
            summary=summary,
            why=why,
            attribution=attribution or (),
            today=today,
        )
    except (GitHubOperationError, ValidationError) as exc:
        print_error(str(exc), safe=True, to_stderr=True)
        raise typer.Exit(1) from exc
    if described.dated_today:
        print_warning(
            MESSAGES.pr.describe_dated_today.format(date=today.isoformat()), to_stderr=True
        )
    if output_format == DescribeFormat.JSON:
        emit_serialized({"title": described.title, "body": described.body}, "json")
        return
    write_stdout(f"{described.title}\n\n{described.body}\n")


@app.command("create")
@dry_run_class("request-plan")
def create_pr(
    title: Annotated[str, typer.Option("--title", "-t", help=HELP.options.title)],
    body: Annotated[str | None, typer.Option("--body", "-b", help=HELP.options.body)] = None,
    body_file: Annotated[
        typer.FileText | None,
        typer.Option("--body-file", "-F", help=HELP.pr.body_file),
    ] = None,
    base: Annotated[
        str | None,
        typer.Option("--base", "-B", help=HELP.pr.create_base),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    head: Annotated[
        str | None,
        typer.Option("--head", "-H", help=HELP.pr.create_head),
    ] = None,
    draft: Annotated[
        bool,
        typer.Option("--draft", "-d", help="Mark pull request as a draft (always enabled)."),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Open a draft pull request, into the default branch unless --base names another.

    It opens the pull request from the branch of the checkout, or from the branch that --head
    names. With --repo and --head, a checkout of one repository opens a pull request in another.
    Every pull request opens as a draft. devops pr ready is the only way to mark it ready for
    review. It sets the Status of the roadmap item the pull request closes to In Progress. It also
    adds the labels that the Conventional Commit title gives, as intake does: fix(ai) gives type/bug
    and scope/ai.

    It checks no title: the check Semantic PR title of CI does. It opens nothing when the title
    names a plan and the body breaks the plan form, where the base branch holds
    openspec/config.yaml.
    """
    resolved_body = _resolve_body_input(body, body_file)
    body_text = resolved_body if resolved_body is not None else ""
    if dry_run or is_dry_run():
        _plan_body_checked(title, body_text, repo, base, offline=True)
        target = _target_repo(repo)
        plan = plan_pr_create(
            title=title,
            body=body_text,
            base=base,
            repo=target,
            head=head,
            read_head_labels=repo is not None,
        )
        render_request_plan(
            MESSAGES.pr.draft_would_open_into.format(base=base or MESSAGES.pr.create_default_base),
            plan,
            (MESSAGES.dry_run.placeholders_note,),
        )
        return
    _require_gh_cli()
    _plan_body_checked(title, body_text, repo, base, offline=False)
    cmd = pr_create_args(title, body_text, base, repo, head)

    res = run_gh(cmd, check=False)
    if res.returncode != 0:
        _report_create_failure(res, base)
        raise typer.Exit(res.returncode)
    if url := res.stdout.strip():
        print_success(MESSAGES.pr.draft_created.format(url=url))
        last = url.rstrip("/").rsplit("/", 1)[-1]
        if last.isdigit():
            _finish_created_pr(repo, int(last), title, base, head=head)
        return
    print_success(
        MESSAGES.pr.draft_created_into.format(base=base or MESSAGES.pr.create_default_base)
    )
    if is_dry_run():
        _plan_title_labels(repo, title, base, head=head)


# =============================================================================
# Command: devops pr ready
# =============================================================================


def _handle_pr_ready_failure(stderr_text: str, number: int) -> None:
    """Handle and explain failures when marking a PR ready; a rate limit is what the gh
    classifier calls one."""
    from devops_cli.security.sanitizer import mask_secrets

    clean_err = mask_secrets(stderr_text.strip()[:256])
    if names_rate_limit(stderr_text):
        # gh's rate-limit messages end with a period of their own.
        print_error(
            f"Failed to mark PR #{number} ready: GitHub GraphQL rate limit exceeded. "
            f"Details: {clean_err.removesuffix('.')}. "
            "Note: GitHub REST API PATCH /pulls does NOT support converting drafts. "
            "Wait for the GraphQL rate limit window to reset or convert via the GitHub web UI.",
            safe=True,
        )
        return
    print_error(f"Failed to mark PR #{number} ready: {clean_err or 'Unknown error'}", safe=True)


def _validate_pr_ready(number: int, owner: str, repo_name: str, pr_data: dict[str, Any]) -> Draft:
    """Hold `pr ready` to draft readiness and to the merge-readiness verdict, and return the judged
    draft, which `mark_ready` judges again before `gh pr ready` (#6123).

    A ready pull request asks a person to merge it, and no required check runs each rule of the
    verdict, so each blocker keeps the draft (#10395). The pull request is a draft until this
    command runs, so its draft state blocks nothing here. GitHub's `blocked` state warns only: a
    ruleset can require a review, which is asked for once the pull request is ready. A head commit
    with no check, into a base branch whose rules require no check, has nothing to wait for, so
    the checks are not judged (#3767, #5408, #7508).
    """
    verdict = assess_merge_readiness(
        pr_data, owner, repo_name, number, options=ReadinessOptions(allow_draft=True)
    )
    from devops_cli.roadmap.implement.implement_pull import Answer, draft_readiness, read_draft

    repo = f"{owner}/{repo_name}"
    pull = PullStatus.model_validate(pr_data)
    try:
        no_ci = verdict.no_ci
        checks = None if no_ci else verdict.checks
        draft = read_draft(
            repo,
            number,
            pull=pull,
            checks=checks,
            declared=True,
            review_records=verdict.review_records,
            read_records=False,
        )
    except (GitHubOperationError, GitHubUnreadError) as exc:
        print_error(f"Cannot mark PR #{number} as ready for review: {exc}", safe=True)
        raise typer.Exit(1) from exc
    if no_ci:
        base = str(pr_data.get("base", {}).get("ref") or "")
        print_info(MESSAGES.pr.readiness_no_ci.format(repo=repo, number=number, base=base))

    readiness = draft_readiness(draft)
    if readiness.answer is Answer.REFUSE:
        print_error(f"Cannot mark PR #{number} as ready for review: {readiness.reason}", safe=True)
        raise typer.Exit(1)
    if readiness.answer is Answer.WAIT:
        print_error(f"Cannot mark PR #{number} as ready for review: {readiness.reason}", safe=True)
        raise typer.Exit(8)

    refused: list[BlockerKind] = []
    for blocker in verdict.blocking:
        if blocker.kind is BlockerKind.BRANCH_PROTECTION:
            print_warning(f"Still blocks the merge: {blocker.text}")
            continue
        print_error(f"Cannot mark PR #{number} as ready for review: {blocker.text}", safe=True)
        refused.append(blocker.kind)
    if refused:
        raise typer.Exit(8 if WAIT_KINDS.issuperset(refused) else 1)
    return draft


def _verify_pr_draft_transition(number: int, owner: str, repo_name: str) -> None:
    """Verify that the pull request transitioned out of draft state."""
    post_data = fetch_pr_details(owner, repo_name, number, runner=run_gh)
    if post_data.get("draft", True):
        print_error(MESSAGES.pr.pr_still_draft_error.format(number=number))
        raise typer.Exit(1)


def _read_pr_to_ready(number: int, owner: str, repo_name: str) -> dict[str, Any]:
    """Read the pull request `pr ready` marks; a failed read stops it, since a pull request it
    cannot read is no proof that its checks pass."""
    return fetch_pr_details(owner, repo_name, number, runner=run_gh)


def _wait_while_check_runs(
    pr_data: dict[str, Any], owner: str, repo_name: str, number: int
) -> None:
    """Exit 8 while a check of the head of pull request `number` runs (#11211).

    A new head starts each check again, so an already ready pull request must not get a
    push-new-head message while one of its checks runs. A failed read of the checks exits 1 with
    its reason, and a head that reports no check keeps the code scanning answer."""
    if pr_data.get("merged") is True:
        return
    from devops_cli.roadmap.implement.implement_pull import running_check_text

    checks = read_pr_checks(number, f"{owner}/{repo_name}", runner=run_gh)
    if checks.unread_reason:
        print_error(checks.unread_reason, safe=True)
        raise typer.Exit(1)
    if checks.reports_nothing or checks.pending_count == 0:
        return
    print_error(running_check_text(checks), safe=True)
    raise typer.Exit(8)


def _refuse_code_scanning_blockers(
    pr_data: dict[str, Any], owner: str, repo_name: str, number: int
) -> None:
    """Print each code scanning blocker of pull request `number` and exit 1 when it holds one.

    A pull request that is already ready runs no draft verdict, so `pr ready` asks for the code
    scanning blockers alone (#10974). The check state of the head is read before the blockers
    (#11211)."""
    blockers = code_scanning_blockers(pr_data, owner, repo_name, number)
    for blocker in blockers:
        print_error(blocker.text, safe=True)
    if blockers:
        raise typer.Exit(1)


_REMOVED_READY_FLAGS = frozenset({"-m", "--monitor", "-f", "--force"})


def _refuse_removed_ready_flags(extra_args: list[str]) -> None:
    """Exit 2 before any `gh` call when a removed `pr ready` option is passed (#5908)."""
    for arg in extra_args:
        flag = arg.partition("=")[0]
        if flag in _REMOVED_READY_FLAGS:
            print_error(
                f"No such option: {flag} (removed from `devops pr ready`; "
                "run `devops pr monitor` separately, or `devops gh pr ready` directly).",
                safe=True,
                to_stderr=True,
            )
            raise typer.Exit(2)


@app.command(
    "ready",
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
@dry_run_class("request-plan")
def ready_pr(
    ctx: typer.Context,
    number: Annotated[int, typer.Argument(help=HELP.pr.number)],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Mark a draft pull request as ready for review once draft readiness allows it.

    It marks the pull request ready only when the merge-readiness verdict of `devops pr
    check-readiness` names no blocker, the draft state apart. It exits 1 and names each blocker,
    or exits 8 while a check runs or GitHub computes the mergeability. A required code scanning
    tool that holds no result on the head blocks, and the blocker gives the fix. GitHub's
    `blocked` state prints as a warning, since a required review comes after ready. `gh pr checks`
    reads the checks. A head commit with no check waits for one, unless the rules of the base
    branch require no check. Then the command says so and marks the pull request ready. On a pull
    request that is already ready, it names the running check and exits 8 while a check of the
    head is pending, exits 1 with the reason when it cannot read the checks, and otherwise names
    each code scanning blocker and exits 1. For an implement pull request, it names each unticked
    task group. Extra `gh pr ready` arguments (such as `--undo`) pass through to `gh pr ready`;
    `--undo` converts a pull request back to draft without running readiness checks. It sets the
    Status of the roadmap item the pull request closes to In Review.
    """
    extra_args = list(ctx.args)
    _refuse_removed_ready_flags(extra_args)
    if dry_run or is_dry_run():
        plan = plan_pr_ready(number, repo=repo, extra_args=extra_args)
        render_request_plan("Planned requests for devops pr ready:", plan)
        return
    _require_gh_cli()
    owner, repo_name = _split_target_repo(repo)
    if not owner:
        print_error("Target repository must be in OWNER/REPO format.")
        raise typer.Exit(1)

    from devops_cli.roadmap.steps.ready import mark_draft, mark_ready

    if "--undo" in extra_args:
        try:
            mark_draft(f"{owner}/{repo_name}", number, extra_args=extra_args)
        except RoadmapImplementError as exc:
            output = getattr(exc, "output", "") or str(exc)
            _handle_pr_ready_failure(output, number)
            raise typer.Exit(1) from exc
        print_success(f"PR #{number} converted to draft.")
        return

    pr_data = _read_pr_to_ready(number, owner, repo_name)
    if pr_data and not pr_data.get("draft", True):
        print_info(MESSAGES.pr.pr_already_ready.format(number=number))
        _wait_while_check_runs(pr_data, owner, repo_name, number)
        _refuse_code_scanning_blockers(pr_data, owner, repo_name, number)
        return

    draft = _validate_pr_ready(number, owner, repo_name, pr_data)

    try:
        mark_ready(f"{owner}/{repo_name}", number, draft=draft, extra_args=extra_args)
    except RoadmapImplementError as exc:
        output = getattr(exc, "output", "") or str(exc)
        _handle_pr_ready_failure(output, number)
        raise typer.Exit(1) from exc

    _verify_pr_draft_transition(number, owner, repo_name)
    print_success(MESSAGES.pr.pr_marked_ready_success.format(number=number))
    _record_status(repo, number, CONST_ROADMAP_STATUS_IN_REVIEW, "ready")


# =============================================================================
# Command: devops pr diff
# =============================================================================


@app.command("diff")
@dry_run_class("request-plan")
def diff_pr(
    number: Annotated[int, typer.Argument(help=HELP.pr.number)],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    color: Annotated[
        str,
        typer.Option("--color", help="Whether to colorize diff (always, never, auto)."),
    ] = "auto",
    name_only: Annotated[
        bool,
        typer.Option("--name-only", help="Display only names of changed files."),
    ] = False,
    patch: Annotated[
        bool,
        typer.Option("--patch", help="Display diff in patch format."),
    ] = False,
    exclude: Annotated[
        list[str] | None,
        typer.Option("--exclude", "-e", help="Exclude files matching glob patterns."),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """View diff of a pull request."""
    if dry_run or is_dry_run():
        plan = plan_pr_diff(
            number,
            color=color,
            repo=repo,
            name_only=name_only,
            patch=patch,
            exclude=exclude,
        )
        render_request_plan("Planned requests for devops pr diff:", plan)
        return
    _require_gh_cli()
    cmd = pr_diff_args(
        number,
        color,
        repo,
        name_only=name_only,
        patch=patch,
        exclude=exclude,
    )
    res = run_gh(cmd, check=False)
    if res.returncode != 0:
        from devops_cli.security.sanitizer import mask_secrets

        clean_err = mask_secrets(res.stderr.strip()[:256])
        print_error(f"Failed to fetch diff for PR #{number}: {clean_err}", safe=True)
        raise typer.Exit(res.returncode)
    if res.stdout:
        from devops_cli.output import write_stream
        from devops_cli.security.sanitizer import mask_secrets

        write_stream(mask_secrets(res.stdout))


# =============================================================================
# Command: devops pr close
# =============================================================================


@app.command(
    "close",
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
@dry_run_class("request-plan")
def close_pr(
    ctx: typer.Context,
    number: Annotated[int, typer.Argument(help=HELP.pr.number)],
    comment: Annotated[
        str | None,
        typer.Option("--comment", "-c", help=HELP.pr.close_comment),
    ] = None,
    delete_branch: Annotated[
        bool,
        typer.Option("--delete-branch", "-d", help=HELP.pr.delete_branch),
    ] = False,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Close a pull request. Extra `gh pr close` arguments pass through to `gh pr close`."""
    extra_args = list(ctx.args)
    if dry_run or is_dry_run():
        plan = plan_pr_close(
            number, comment=comment, delete_branch=delete_branch, repo=repo, extra_args=extra_args
        )
        render_request_plan("Planned requests for devops pr close:", plan)
        return
    _require_gh_cli()
    cmd = pr_close_args(number, comment, delete_branch, repo, extra_args=extra_args)
    res = run_gh(cmd, check=False)
    if res.returncode != 0:
        from devops_cli.security.sanitizer import mask_secrets

        clean_err = mask_secrets(res.stderr.strip()[:256])
        print_error(f"Failed to close PR #{number}: {clean_err}", safe=True)
        raise typer.Exit(res.returncode)
    print_success(MESSAGES.pr.pr_closed_success.format(number=number))


def post_github_comment(
    group: Literal["pr", "issue"],
    number: int,
    *,
    body: str | None = None,
    body_file: str | None = None,
    repo: str | None = None,
    dry_run: bool = False,
) -> None:
    """Validate flags and run `gh pr comment` or `gh issue comment` once (`max_retries=0`)."""
    if body is not None and body_file is not None:
        raise typer.BadParameter(
            "Cannot pass both --body and --body-file.",
            param_hint="'--body' / '--body-file'",
        )
    if body is None and body_file is None:
        raise typer.BadParameter(
            "Provide either --body or --body-file.",
            param_hint="'--body' / '--body-file'",
        )
    if dry_run or is_dry_run():
        plan = (
            plan_pr_comment(number, body=body, body_file=body_file, repo=repo)
            if group == "pr"
            else plan_issue_comment(number, body=body, body_file=body_file, repo=repo)
        )
        render_request_plan(
            f"Planned requests for devops {group} comment:",
            plan,
            described=True,
        )
        return
    _require_gh_cli()
    cmd = (
        pr_comment_args(number, body=body, body_file=body_file, repo=repo)
        if group == "pr"
        else issue_comment_args(number, body=body, body_file=body_file, repo=repo)
    )
    res = run_gh(cmd, check=False, max_retries=0)
    if res.returncode != 0:
        if res.stderr.strip():
            print_error(res.stderr.strip(), prefix=False)
        raise typer.Exit(res.returncode)
    if res.stdout.strip():
        write_stdout(res.stdout if res.stdout.endswith("\n") else res.stdout + "\n")


@app.command("comment", help=HELP.pr.comment)
@dry_run_class("request-plan")
def comment_pr(
    number: Annotated[int, typer.Argument(min=1, help=HELP.pr.number)],
    body: Annotated[str | None, typer.Option("--body", "-b", help=HELP.pr.comment_body)] = None,
    body_file: Annotated[
        str | None, typer.Option("--body-file", "-F", help=HELP.pr.comment_body_file)
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Post a comment on a pull request."""
    post_github_comment(
        "pr",
        number,
        body=body,
        body_file=body_file,
        repo=repo,
        dry_run=dry_run,
    )


# =============================================================================
# Command: devops pr check-readiness
# =============================================================================


def _render_threads_table(threads: list[Any]) -> None:
    """Render PR review threads as a rich table."""
    from devops_cli.security.sanitizer import mask_secrets

    rows: list[list[str]] = []
    for t in threads:
        status = (
            "[status.ok]Resolved[/status.ok]"
            if t.is_resolved
            else "[bold][status.warn]Open[/status.warn][/bold]"
        )
        loc = f"{t.path}:{t.line}" if t.line else t.path
        author = t.comments[0].author if t.comments else ""
        raw_body = mask_secrets(t.comments[0].body) if (t.comments and t.comments[0].body) else ""
        first_comment = (raw_body[:50] + "...") if len(raw_body) > 50 else raw_body
        first_comment = first_comment.replace("\n", " ")
        rows.append([t.id, status, loc, author, first_comment])

    print_table(
        title="PR Review Discussion Threads",
        columns=["Thread ID", "Status", "Location", "Author", "First Comment"],
        rows=rows,
    )


def _resolve_readiness_target(repo: str | None, number: int | None) -> tuple[str, str, int]:
    """Resolve repository owner, name and target PR number."""
    from devops_cli.github.pr_monitor import resolve_branch_pr_number

    target_repo = _target_repo(repo)
    if not target_repo or "/" not in target_repo:
        print_error("Target repository must be in OWNER/REPO format.")
        raise typer.Exit(1)

    owner, repo_name = target_repo.split("/", 1)
    pr_num = number or resolve_branch_pr_number(owner=owner, repo=repo_name)
    return owner, repo_name, pr_num


def _check_pr_terminal_state(pr_data: dict[str, Any], pr_num: int) -> bool:
    """Check if PR is already merged or closed unmerged.

    Returns True if PR is merged (caller should return success).
    Raises typer.Exit(1) if PR is closed without merging.
    Returns False if PR is open.
    """
    if pr_data.get("merged") is True:
        base_ref = pr_data.get("base", {}).get("ref", "")
        print_success(MESSAGES.pr.pr_already_merged.format(number=pr_num, base=base_ref))
        return True

    if pr_data.get("state", "").lower() == "closed":
        print_error(MESSAGES.pr.pr_closed_unmerged.format(number=pr_num))
        raise typer.Exit(1)

    return False


def _auto_resolve_replied_threads(owner: str, repo_name: str, pr_num: int) -> None:
    """Auto-resolve review discussion threads that already have replies."""
    from devops_cli.github.pr_threads import resolve_all_pr_review_threads

    resolved = resolve_all_pr_review_threads(owner, repo_name, pr_num, only_replied=True)
    count = sum(1 for r in resolved if r.success and r.is_resolved)
    if count > 0:
        print_success(f"Auto-resolved {count} replied review discussion thread(s).")


def _render_merge_readiness(verdict: MergeReadiness, pr_num: int) -> None:
    """Print the verdict's advisories, the threads that block it, the defect state line, and then
    its blockers or the success line, exiting with code 1 if anything blocks."""
    for advisory in verdict.advisories:
        if advisory.level is AdvisoryLevel.INFO:
            print_info(advisory.text)
        else:
            print_warning(advisory.text)
    if verdict.threads_to_show:
        _render_threads_table(list(verdict.threads_to_show))
    if any(blocker.kind is BlockerKind.CHECKS_FAILING for blocker in verdict.blocking):
        print_warning(MESSAGES.pr.failed_check_log_hint.format(run_id="<run_id>"))
    if verdict.defect_state is not None:
        typer.echo(f"Defect: {verdict.defect_state}")
    _emit_readiness_status(list(verdict.blocking), pr_num)


def _emit_readiness_status(blocking: list[Blocker], pr_num: int) -> None:
    """Print readiness blockers or success message, raising VerdictExit for real blockers and
    typer.Exit when every blocker is a read failure (#9658)."""
    if not blocking:
        print_success(f"PR #{pr_num} satisfies merge readiness: 0 conflicts, 0 unresolved threads.")
        return

    for blocker in blocking:
        print_error(blocker.text, prefix=False)
    if any(blocker.kind not in READ_FAILURE_KINDS for blocker in blocking):
        raise VerdictExit(1)
    raise typer.Exit(1)


def _evaluate_pr_readiness(
    pr_data: dict[str, Any],
    owner: str,
    repo_name: str,
    pr_num: int,
    *,
    options: ReadinessOptions,
    runner: Any = run_gh,
) -> MergeReadiness:
    """Shared readiness helper for `check-readiness` and `merge-check` (#9737): combines
    `assess_merge_readiness` with `read_draft` / `draft_readiness` in one pass."""
    verdict = assess_merge_readiness(
        pr_data, owner, repo_name, pr_num, options=options, runner=runner
    )
    pull = PullStatus.model_validate(pr_data)
    is_draft = pr_data.get("draft", False)
    repo_slug = f"{owner}/{repo_name}"
    from devops_cli.roadmap.implement.implement_pull import Answer, draft_readiness, read_draft

    try:
        draft = read_draft(
            repo_slug,
            pr_num,
            pull=pull,
            checks=None,
            declared=not is_draft,
            review_records=verdict.review_records,
            read_records=False,
        )
        readiness = draft_readiness(draft)
        if readiness.answer is Answer.REFUSE:
            blocker = Blocker(
                BlockerKind.READINESS,
                MESSAGES.pr.readiness_blocked.format(number=pr_num, reason=readiness.reason),
            )
            verdict = dataclasses.replace(verdict, blocking=(*verdict.blocking, blocker))
    except (GitHubOperationError, GitHubUnreadError) as exc:
        blocker = Blocker(
            BlockerKind.READINESS_UNREAD,
            MESSAGES.pr.readiness_unread.format(number=pr_num, error=exc),
        )
        verdict = dataclasses.replace(verdict, blocking=(*verdict.blocking, blocker))
    return verdict


def _list_cluster_jobs(labels: dict[str, str] | Any) -> tuple[Any, ...]:
    """List cluster Jobs matching `labels` via `ClusterJobs.list_jobs` (#9737)."""
    from devops_cli.k8s.cluster_job_api import ClusterJobs

    return ClusterJobs().list_jobs(labels)


@app.command("check-readiness")
@dry_run_class("request-plan")
def check_readiness(
    number: Annotated[
        int | None,
        typer.Argument(help="PR number to verify (defaults to current branch PR)"),
    ] = None,
    allow_draft: Annotated[
        bool,
        typer.Option("--allow-draft", help=HELP.pr.readiness_allow_draft),
    ] = False,
    allow_pending_checks: Annotated[
        bool,
        typer.Option("--allow-pending-checks", help=HELP.pr.readiness_allow_pending_checks),
    ] = False,
    allow_blocked_state: Annotated[
        bool,
        typer.Option(
            "--allow-blocked-state",
            help="Allow mergeable_state 'blocked' (e.g. when executing within CI while checks/approvals are pending)",
        ),
    ] = False,
    auto_resolve: Annotated[
        bool,
        typer.Option(
            "--auto-resolve",
            help=HELP.pr.check_readiness_auto_resolve,
        ),
    ] = False,
    allow_replied_threads: Annotated[
        bool,
        typer.Option(
            "--allow-replied-threads",
            help=HELP.pr.allow_replied_threads,
        ),
    ] = False,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Validate PR merge readiness: conflicts, draft state, checks, review threads, grounding
    and draft readiness.

    Grounding applies where the base holds openspec/changes/. The PR targets the default branch.
    It closes one or more open issues of its own repository that each hold a priority/*
    label: roadmap items. GitHub closes those issues when the PR merges. The PR
    adds openspec/changes/archive/<date>-<issue>-<slug>/, which uv run devops openspec archive
    writes for each issue's change. Only those archives write openspec/specs/ and
    openspec/changes/archive/. An implement pull request must have every task group ticked.
    The final paragraph of the body has no line that starts with Refs #: release-please writes
    such a line as a closing reference in the release pull request, and GitHub then closes the
    issue that it names.
    """
    if dry_run or is_dry_run():
        target_repo = _target_repo(repo)
        plan = plan_pr_check_readiness(number, auto_resolve=auto_resolve, repo=target_repo)
        render_request_plan("Planned requests for devops pr check-readiness:", plan)
        return
    owner, repo_name, pr_num = _resolve_readiness_target(repo, number)
    pr_data = fetch_pr_details(owner, repo_name, pr_num, runner=run_gh)

    if _check_pr_terminal_state(pr_data, pr_num):
        return

    if auto_resolve:
        _auto_resolve_replied_threads(owner, repo_name, pr_num)

    options = ReadinessOptions(
        allow_draft=allow_draft,
        allow_blocked_state=allow_blocked_state,
        allow_replied_threads=allow_replied_threads,
        allow_pending_checks=allow_pending_checks,
    )
    verdict = _evaluate_pr_readiness(
        pr_data, owner, repo_name, pr_num, options=options, runner=run_gh
    )
    _render_merge_readiness(verdict, pr_num)


@app.command("merge-check")
@dry_run_class("request-plan")
def merge_check(
    number: Annotated[
        int | None,
        typer.Argument(help="PR number to check (defaults to current branch PR)"),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Read-only merge gate: verify open/draft, clean merge state, required checks, threads,
    readiness, active cluster Jobs, title length, and clean review records from two distinct
    lenses on the head commit. Print one line per criterion, then the line `lenses:` with each
    clean lens and its number of clean records. Exit 0 only when every criterion passes."""
    if dry_run or is_dry_run():
        target_repo = _target_repo(repo)
        plan = plan_pr_check_readiness(number, auto_resolve=False, repo=target_repo)
        render_request_plan("Planned requests for devops pr merge-check:", plan)
        return
    from devops_cli.github.merge_check import evaluate_merge_check

    owner, repo_name, pr_num = _resolve_readiness_target(repo, number)
    pr_data = fetch_pr_details(owner, repo_name, pr_num, runner=run_gh)
    verdict = _evaluate_pr_readiness(
        pr_data, owner, repo_name, pr_num, options=ReadinessOptions(), runner=run_gh
    )
    report = evaluate_merge_check(
        pr_data,
        verdict,
        owner,
        repo_name,
        pr_num,
        list_jobs=_list_cluster_jobs,
        runner=run_gh,
    )
    for item in report.criteria:
        typer.echo(item.format_line())
    typer.echo(report.lenses_line)
    if not report.passed:
        if report.only_read_errors:
            raise typer.Exit(1)
        raise VerdictExit(1)


# =============================================================================
# Command: devops pr update-branch
# =============================================================================

_build_update_branch_cmd = build_update_branch_cmd
_parse_update_error = parse_update_error
_plan_update_single_pr = plan_update_single_pr


def _execute_update_branch(cmd: list[str]) -> tuple[bool, str]:
    """Execute update-branch gh api command and return (success, message)."""
    res = run_gh(cmd, check=False, quiet=True)
    if res.returncode == 0:
        return True, "Branch update requested successfully."
    error_msg = parse_update_error(res.stderr or res.stdout)
    return False, error_msg


def _update_single_pr(
    number: int,
    repo: str | None = None,
    expected_head_sha: str | None = None,
    dry_run: bool = False,
) -> tuple[bool, str]:
    """Merge the base branch into pull request `number` only when a required check failed on its
    head and GitHub reports no conflict; print the reason and change nothing in every other
    case (docs/SDLC.md, No Catch-Up Updates)."""
    _require_gh_cli()
    target_repo = _target_repo(repo)
    if not target_repo or "/" not in target_repo:
        print_error("Target repository must be in OWNER/REPO format.", prefix=False)
        return False, "Target repository could not be determined."

    if dry_run or is_dry_run():
        plan = _plan_update_single_pr(
            number=number,
            target_repo=target_repo,
            expected_head_sha=expected_head_sha,
        )
        render_request_plan(
            MESSAGES.pr.update_dry_run_heading.format(number=number),
            plan,
            (MESSAGES.dry_run.placeholders_note,),
        )
        return True, "dry-run"

    pr = _shown_pr(number, target_repo)
    base_ref = str(pr.get("base", {}).get("ref", ""))
    pre_sha = str(pr.get("head", {}).get("sha", ""))
    if not base_ref or not pre_sha:
        print_error(MESSAGES.pr.update_pr_unread.format(number=number), prefix=False)
        return False, "unread"

    if merge_conflict(pr.get("mergeable"), str(pr.get("mergeable_state") or "")):
        print_error(MESSAGES.pr.update_conflict.format(number=number, base=base_ref), prefix=False)
        return False, "conflict"

    failed, unread = failed_required_checks(target_repo, base_ref, pre_sha)
    if unread:
        print_error(
            MESSAGES.pr.update_checks_unread.format(number=number, error=unread), prefix=False
        )
        return False, unread
    if not failed:
        print_info(MESSAGES.pr.update_no_failed_check.format(number=number, base=base_ref))
        return True, "no failed required check"

    print_info(MESSAGES.pr.update_failed_checks.format(number=number, checks=", ".join(failed)))
    cmd = _build_update_branch_cmd(target_repo, number, expected_head_sha or pre_sha)
    success, message = _execute_update_branch(cmd)
    if not success:
        print_error(
            MESSAGES.pr.update_branch_failed.format(number=number, error=message),
            prefix=False,
        )
        return False, message

    print_success(MESSAGES.pr.update_branch_success.format(number=number, base=base_ref))
    return True, message


@app.command("update-branch")
@dry_run_class("request-plan")
def update_pr(
    number: Annotated[
        int,
        typer.Argument(help=HELP.pr.update_number),
    ],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    expected_head_sha: Annotated[
        str | None,
        typer.Option("--expected-head-sha", help=HELP.pr.update_expected_head_sha),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Merge the base branch into a pull request only when a required check failed on its head."""
    _require_gh_cli()
    if dry_run:
        set_dry_run(True)

    success, _ = _update_single_pr(
        number=number,
        repo=repo,
        expected_head_sha=expected_head_sha,
        dry_run=dry_run,
    )
    if not success and not (dry_run or is_dry_run()):
        raise typer.Exit(1)


def _fetch_pr_view_payload(number: int, repo: str | None = None) -> dict[str, Any] | None:
    """Fetch PR metadata and files via gh pr view."""
    cmd = pr_view_payload_args(number, repo)
    res = run_gh(cmd, check=False)
    if res.returncode != 0 or not res.stdout.strip():
        return None
    try:
        data = json.loads(res.stdout)
        return cast(dict[str, Any], data) if isinstance(data, dict) else None
    except json.JSONDecodeError, ValueError:
        return None


def _fetch_merged_prs_payload(limit: int, repo: str | None = None) -> list[dict[str, Any]]:
    """Fetch recent merged pull requests including file data.

    Raise `GitHubUnreadError` when `gh pr list` fails or its answer is not a JSON list.
    """
    cmd = merged_prs_payload_args(limit, repo)
    res = run_gh(cmd, check=False)
    operation = "gh_pr_hardening_report_pull_request_list"
    prefix = "GitHub gave no readable pull-request list for the hardening report: "
    not_a_list = f"{prefix}the answer is not a JSON list"
    if res.returncode != 0:
        reason = res.stderr.strip() or f"gh exited with status {res.returncode}"
        raise GitHubUnreadError(
            f"{prefix}{reason}",
            operation=operation,
            details={"stderr": res.stderr},
        )
    if not res.stdout.strip():
        raise GitHubUnreadError(not_a_list, operation=operation, details={"stderr": res.stderr})
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError, ValueError:
        raise GitHubUnreadError(
            not_a_list, operation=operation, details={"stderr": res.stderr}
        ) from None
    if not isinstance(data, list):
        raise GitHubUnreadError(not_a_list, operation=operation, details={"stderr": res.stderr})
    return cast(list[dict[str, Any]], data)


def _ensure_pr_files(pr_item: dict[str, Any], repo: str | None = None) -> list[dict[str, Any]]:
    """Ensure PR payload includes files list, querying view if needed."""
    files = pr_item.get("files")
    if files is not None and isinstance(files, list):
        return cast(list[dict[str, Any]], files)
    number = int(pr_item.get("number", 0))
    if number > 0:
        viewed = _fetch_pr_view_payload(number, repo=repo)
        if viewed and isinstance(viewed.get("files"), list):
            return cast(list[dict[str, Any]], viewed["files"])
    return []


def _render_hardening_table(audits: list[PRHardeningAudit]) -> None:
    """Render audited defect pull requests as a formatted terminal table."""
    rows: list[list[str]] = []
    for a in audits:
        surfaces_desc = (
            ", ".join(f"{s} (+{a.surface_additions[s]})" for s in a.hardened_surfaces)
            if a.is_hardened
            else "—"
        )
        status_desc = (
            "[status.ok]Hardened[/status.ok]"
            if a.is_hardened
            else "[status.error]Missing[/status.error]"
        )
        rows.append(
            [
                f"#{a.number}",
                a.title,
                ", ".join(a.classification.reasons) or "defect",
                status_desc,
                surfaces_desc,
            ]
        )
    print_table(
        title=MESSAGES.pr.hardening_report_title,
        columns=[
            ("#", "right"),
            ("Title", "bold"),
            ("Defect Classification", "accent"),
            "Status",
            ("Surfaces Added", "status.ok"),
        ],
        rows=rows,
    )


def _render_hardening_json(audits: list[PRHardeningAudit]) -> None:
    """Emit JSON payload for audited defect pull requests."""
    payload = [
        {
            "pr_number": a.number,
            "title": a.title,
            "is_defect": a.classification.is_defect,
            "reasons": list(a.classification.reasons),
            "is_hardened": a.is_hardened,
            "empty_files": a.empty_file_list,
            "surfaces": a.surface_additions,
            "hardened_surfaces": list(a.hardened_surfaces),
        }
        for a in audits
    ]
    write_stdout(json.dumps(payload, indent=2) + "\n")


def _audit_single_pr(
    pr: int,
    repo: str | None,
    output_format: str,
    fail_on_missing: bool,
) -> None:
    """Audit hardening compliance for a single pull request by number."""
    payload = _fetch_pr_view_payload(pr, repo=repo)
    if payload is None:
        print_error(f"Failed to fetch pull request #{pr}")
        raise typer.Exit(1)

    files = payload.get("files")
    if not files:
        print_error(MESSAGES.pr.hardening_report_empty_files.format(number=pr))
        if fail_on_missing:
            raise typer.Exit(1)
        return

    classification = classify_defect_pr(payload.get("title", ""), payload.get("labels", []))
    if not classification.is_defect:
        print_info(MESSAGES.pr.hardening_report_pr_not_defect.format(number=pr))
        return

    audit = audit_pr_hardening(pr, payload.get("title", ""), payload.get("labels", []), files)
    if output_format.lower() == "json":
        _render_hardening_json([audit])
        if fail_on_missing and not audit.is_hardened:
            raise typer.Exit(1)
        return

    _render_hardening_table([audit])
    if audit.is_hardened:
        surfaces_str = ", ".join(
            f"{s} (+{audit.surface_additions[s]})" for s in audit.hardened_surfaces
        )
        print_success(
            MESSAGES.pr.hardening_report_single_passed.format(number=pr, surfaces=surfaces_str)
        )
    else:
        print_error(MESSAGES.pr.hardening_report_single_failed.format(number=pr))
        if fail_on_missing:
            raise typer.Exit(1)


def _audit_all_defect_prs(
    limit: int,
    repo: str | None,
    output_format: str,
    fail_on_missing: bool,
) -> None:
    """Audit hardening compliance for all merged defect pull requests."""
    raw_prs = _fetch_merged_prs_payload(limit=limit, repo=repo)
    audits: list[PRHardeningAudit] = []
    for item in raw_prs:
        classification = classify_defect_pr(item.get("title", ""), item.get("labels", []))
        if classification.is_defect:
            files = _ensure_pr_files(item, repo=repo)
            audit = audit_pr_hardening(
                item.get("number", 0), item.get("title", ""), item.get("labels", []), files
            )
            audits.append(audit)

    if not audits:
        print_info(MESSAGES.pr.hardening_report_no_defects)
        return

    if output_format.lower() == "json":
        _render_hardening_json(audits)
        missing_count = sum(1 for a in audits if not a.is_hardened)
        if fail_on_missing and missing_count > 0:
            raise typer.Exit(1)
        return

    _render_hardening_table(audits)
    total = len(audits)
    hardened = sum(1 for a in audits if a.is_hardened)
    missing = total - hardened
    if missing > 0:
        print_warning(
            MESSAGES.pr.hardening_report_failed.format(missing_count=missing, total_count=total)
        )
        if fail_on_missing:
            raise typer.Exit(1)
    else:
        print_success(MESSAGES.pr.hardening_report_passed.format(count=total))


@app.command("hardening-report", help=HELP.pr.hardening_report)
@dry_run_class("request-plan")
def hardening_report_cmd(
    pr: Annotated[int | None, typer.Option("--pr", help=HELP.pr.hardening_report_pr)] = None,
    fail_on_missing: Annotated[
        bool, typer.Option("--fail-on-missing", help=HELP.pr.hardening_report_fail_on_missing)
    ] = False,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", "-n", min=1, help="Maximum number of merged PRs to inspect")
    ] = 100,
    output_format: Annotated[
        TableJsonFormat,
        typer.Option("--format", "-f", help="Output format (table, json)", case_sensitive=False),
    ] = TableJsonFormat.TABLE,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Audit merged defect pull requests for guardrail additions to declared hardening surfaces."""
    if dry_run or is_dry_run():
        plan = plan_pr_hardening_report(pr=pr, limit=limit, repo=repo)
        if output_format.lower() == "json":
            from devops_cli.output import print as print_out

            payload = {
                "dry_run": True,
                "audits": [],
                "requests": [dataclasses.asdict(req) for req in plan],
            }
            print_out(json.dumps(payload, indent=2))
            return
        render_request_plan("Planned requests for devops pr hardening-report:", plan)
        return
    if pr is not None:
        _audit_single_pr(
            pr, repo=repo, output_format=output_format, fail_on_missing=fail_on_missing
        )
    else:
        _audit_all_defect_prs(
            limit=limit, repo=repo, output_format=output_format, fail_on_missing=fail_on_missing
        )


# =============================================================================
# Command Group: devops pr threads
# =============================================================================

threads_app = new_typer(
    help=HELP.pr.threads_app,
    no_args_is_help=True,
)
app.add_typer(threads_app, name="threads")


@threads_app.command("list")
@dry_run_class("request-plan")
def list_threads(
    number: Annotated[int, typer.Argument(help=HELP.pr.number)],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    unresolved_only: Annotated[
        bool,
        typer.Option("--unresolved-only", "-u", help=HELP.pr.unresolved_only),
    ] = False,
    output_format: Annotated[
        TableJsonFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = TableJsonFormat.TABLE,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List PR review discussion threads, file locations, and comments."""
    if dry_run or is_dry_run():
        target_repo = _target_repo(repo)
        plan = plan_pr_threads_list(number, unresolved_only=unresolved_only, repo=target_repo)
        if output_format.lower() == "json":
            from devops_cli.output import print as print_out

            payload = {
                "dry_run": True,
                "threads": [],
                "requests": [dataclasses.asdict(req) for req in plan],
            }
            print_out(json.dumps(payload, indent=2))
            return
        render_request_plan("Planned requests for devops pr threads list:", plan)
        return
    from devops_cli.github.pr_threads import list_pr_review_threads

    target_repo = _target_repo(repo)
    if not target_repo or "/" not in target_repo:
        print_error("Target repository must be in OWNER/REPO format.")
        raise typer.Exit(1)

    owner, repo_name = target_repo.split("/", 1)
    threads = []
    try:
        threads = list_pr_review_threads(owner, repo_name, number, unresolved_only=unresolved_only)
    except GitHubOperationError as exc:
        print_error(f"Failed to retrieve PR #{number} review threads: {exc}")
        raise typer.Exit(1) from exc

    if output_format == "json":
        from devops_cli.output import print as print_out

        print_out(json.dumps([t.model_dump() for t in threads], indent=2))
        return

    if not threads:
        msg = (
            "No unresolved review threads found."
            if unresolved_only
            else "No review threads found on PR."
        )
        print_success(msg)
        return

    _render_threads_table(threads)


@threads_app.command("reply")
@dry_run_class("request-plan")
def reply_thread(
    thread_id: Annotated[str, typer.Argument(help=HELP.pr.thread_id)],
    body: Annotated[str, typer.Argument(help=HELP.pr.reply_body)],
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Post an in-thread reply to a PR review discussion thread."""
    if dry_run or is_dry_run():
        plan = plan_pr_threads_reply(thread_id, body)
        render_request_plan("Planned requests for devops pr threads reply:", plan)
        return
    from devops_cli.github.pr_threads import reply_pr_review_thread

    comment = reply_pr_review_thread(thread_id, body)
    print_success(f"In-thread reply posted successfully (Comment ID: [bold]{comment.id}[/bold])")


def _validate_thread_reply_before_resolution(thread_id: str) -> None:
    """Ensure a review thread has a non-opener reply before allowing resolution."""
    from devops_cli.github.pr_threads import get_pr_review_thread, has_non_opener_reply

    try:
        thread = get_pr_review_thread(thread_id)
    except Exception as exc:
        print_error(f"Failed to fetch review thread {thread_id}: {exc}", prefix=False)
        raise typer.Exit(1) from exc

    if not has_non_opener_reply(thread):
        print_error(
            f"Thread {thread_id} has no reply from someone other than the thread opener. "
            "Pass --without-reply to force resolution.",
            prefix=False,
        )
        raise typer.Exit(1)


@threads_app.command("resolve")
@dry_run_class("request-plan")
def resolve_threads(
    thread_ids: Annotated[list[str], typer.Argument(help=HELP.pr.thread_ids)],
    without_reply: Annotated[
        bool,
        typer.Option(
            "--without-reply",
            "-w",
            help=HELP.pr.threads_without_reply,
        ),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Programmatically mark one or more PR review discussion threads as resolved."""
    if dry_run or is_dry_run():
        plan = plan_pr_threads_resolve(thread_ids, without_reply=without_reply)
        render_request_plan("Planned requests for devops pr threads resolve:", plan)
        return
    from devops_cli.github.pr_threads import resolve_pr_review_thread

    if not without_reply:
        for tid in thread_ids:
            _validate_thread_reply_before_resolution(tid)

    resolved_count = 0
    for tid in thread_ids:
        res = resolve_pr_review_thread(tid)
        if res.success:
            resolved_count += 1
            print_success(f"Thread [bold]{tid}[/bold] marked as resolved.")

    print_success(f"Successfully resolved {resolved_count}/{len(thread_ids)} review thread(s).")


@threads_app.command("unresolve")
@dry_run_class("request-plan")
def unresolve_thread(
    thread_id: Annotated[str, typer.Argument(help=HELP.pr.thread_id)],
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Reopen a previously resolved PR review discussion thread."""
    if dry_run or is_dry_run():
        plan = plan_pr_threads_unresolve(thread_id)
        render_request_plan("Planned requests for devops pr threads unresolve:", plan)
        return
    from devops_cli.github.pr_threads import unresolve_pr_review_thread

    res = unresolve_pr_review_thread(thread_id)
    if res.success:
        print_success(f"Thread [bold]{thread_id}[/bold] reopened (unresolved).")


@threads_app.command("resolve-all")
@dry_run_class("request-plan")
def resolve_all_threads_cmd(
    number: Annotated[int, typer.Argument(help=HELP.pr.number)],
    only_replied: Annotated[
        bool,
        typer.Option("--only-replied/--all", help=HELP.pr.threads_only_replied),
    ] = True,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Resolve all or replied review discussion threads for a pull request."""
    if dry_run or is_dry_run():
        target_repo = _target_repo(repo)
        plan = plan_pr_threads_resolve_all(number, only_replied=only_replied, repo=target_repo)
        render_request_plan("Planned requests for devops pr threads resolve-all:", plan)
        return
    from devops_cli.github.pr_threads import resolve_all_pr_review_threads

    target_repo = _target_repo(repo)
    if not target_repo or "/" not in target_repo:
        print_error("Target repository must be in OWNER/REPO format.")
        raise typer.Exit(1)

    owner, repo_name = target_repo.split("/", 1)
    results = resolve_all_pr_review_threads(owner, repo_name, number, only_replied=only_replied)
    if not results:
        print_info(f"No unresolved candidate review threads found on PR #{number}.")
        return

    successful = [r for r in results if r.success and r.is_resolved]
    print_success(f"Resolved {len(successful)}/{len(results)} review thread(s) on PR #{number}.")


@app.command("review-record")
@dry_run_class("request-plan")
def pr_review_record(
    number: Annotated[int, typer.Argument(help=HELP.pr.number)],
    head: Annotated[str, typer.Option("--head", help=HELP.pr.review_record_head)],
    verdict: Annotated[str, typer.Option("--verdict", help=HELP.pr.review_record_verdict)],
    lens: Annotated[str, typer.Option("--lens", help=HELP.pr.review_record_lens)],
    command: Annotated[
        list[str] | None,
        typer.Option("--command", help=HELP.pr.review_record_command),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Record a clean or defective review bound to the pull request head SHA."""
    from devops_cli.ai.personas import Persona
    from devops_cli.github.review_records import (
        ReviewVerdict,
        plan_pr_review_record,
        record_pr_review,
    )

    try:
        parsed_verdict = ReviewVerdict(verdict.strip().lower())
    except ValueError as exc:
        valid = ", ".join(v.value for v in ReviewVerdict)
        raise ValidationError(f"Invalid --verdict {verdict!r}. Choose from: {valid}.") from exc

    try:
        parsed_lens = Persona(lens.strip().lower())
    except ValueError as exc:
        valid = ", ".join(p.value for p in Persona)
        raise ValidationError(f"Invalid --lens {lens!r}. Choose from: {valid}.") from exc

    target_repo = _target_repo(repo)
    if dry_run or is_dry_run():
        plan = plan_pr_review_record(number, repo=target_repo)
        render_request_plan("Planned requests for devops pr review-record:", plan)
        return

    if not target_repo or "/" not in target_repo:
        print_error("Target repository must be in OWNER/REPO format.")
        raise typer.Exit(1)

    posted = record_pr_review(
        target_repo,
        number,
        head=head,
        verdict=parsed_verdict,
        lens=parsed_lens,
        commands=command or (),
    )
    if posted:
        print_success(
            f"Recorded {parsed_verdict.value} review ({parsed_lens.value}) on PR #{number} at {head}."
        )
    else:
        print_info(
            f"Review record ({parsed_lens.value}) on PR #{number} at {head} is already up to date."
        )


@app.command("review-records")
@dry_run_class("request-plan")
def pr_review_records(
    number: Annotated[int, typer.Argument(help=HELP.pr.number)],
    as_json: Annotated[
        bool,
        typer.Option("--json", help=HELP.pr.review_records_json),
    ] = False,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List current-head review records and distinct clean lenses for a pull request."""
    from devops_cli.github.review_records import (
        plan_pr_review_records,
        read_pr_review_records,
    )

    target_repo = _target_repo(repo)
    if dry_run or is_dry_run():
        plan = plan_pr_review_records(number, repo=target_repo)
        render_request_plan("Planned requests for devops pr review-records:", plan)
        return

    if not target_repo or "/" not in target_repo:
        print_error("Target repository must be in OWNER/REPO format.")
        raise typer.Exit(1)

    summary = read_pr_review_records(target_repo, number)
    if as_json:
        write_stdout(json.dumps(summary.model_dump(mode="json"), indent=2) + "\n")
        return

    print_info(
        f"PR #{number} head {summary.head}: {summary.clean_lens_count} distinct clean lens(es)"
        + (f" ({', '.join(summary.clean_lenses)})" if summary.clean_lenses else "")
        + f", {len(summary.stale_records)} stale record(s)."
    )
    if summary.records:
        rows = [
            [rec.lens.value, rec.verdict.value, rec.author or "-", ", ".join(rec.commands) or "-"]
            for rec in summary.records
        ]
        print_table(
            f"Current-Head Review Records (PR #{number})",
            ["Lens", "Verdict", "Author", "Commands"],
            rows,
        )


@app.command("merge")
@dry_run_class("request-plan")
def merge_pr(
    number: Annotated[int, typer.Argument(min=1, help=HELP.pr.number)],
    match_head_commit: Annotated[
        str | None,
        typer.Option("--match-head-commit", help=HELP.pr.merge_match_head_commit),
    ] = None,
    review: Annotated[
        str | None,
        typer.Option("--review", help=HELP.pr.merge_review),
    ] = None,
    auto: Annotated[
        bool,
        typer.Option("--auto", help=HELP.pr.merge_auto),
    ] = False,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Squash-merge a pull request after verifying policy, head SHA, review evidence, and checks."""
    from devops_cli.config.settings import load_settings
    from devops_cli.core.caller import is_agent_caller
    from devops_cli.github.pr_merge import (
        plan_pr_merge,
        pr_merge_args,
        validate_merge_inputs,
        validate_merge_policy,
        verify_merge_checks,
        verify_pull_head_and_review,
    )
    from devops_cli.github.session import get_github_session

    target_repo = _target_repo(repo)
    if not target_repo or "/" not in target_repo:
        print_error(MESSAGES.pr.describe_no_repo, safe=True, to_stderr=True)
        raise typer.Exit(1)

    if dry_run or is_dry_run():
        planned_head = (match_head_commit or "<sha>").strip() or "<sha>"
        try:
            plan = plan_pr_merge(
                number,
                target_repo,
                match_head_commit=planned_head,
                review_url=review,
                auto=auto,
            )
        except GitHubOperationError as exc:
            print_error(str(exc), safe=True, to_stderr=True)
            raise typer.Exit(1) from exc
        render_request_plan("Planned requests for devops pr merge:", plan)
        return

    agent = is_agent_caller()
    settings = load_settings()
    try:
        validate_merge_policy(
            target_repo,
            agent_caller=agent,
            allowed_repositories=settings.pr.merge.agent_repositories,
        )
        expected_head = validate_merge_inputs(
            match_head_commit=match_head_commit,
            review_url=review,
            agent_caller=agent,
        )
    except GitHubOperationError as exc:
        print_error(str(exc), safe=True, to_stderr=True)
        raise typer.Exit(1) from exc

    try:
        actual_head = verify_pull_head_and_review(
            get_github_session(),
            target_repo,
            number,
            expected_head=expected_head,
            review_url=review,
        )
        if not auto:
            verify_merge_checks(number, target_repo, runner=run_gh)
    except GitHubOperationError as exc:
        print_error(str(exc), safe=True, to_stderr=True)
        raise typer.Exit(1) from exc

    _require_gh_cli()
    cmd = pr_merge_args(number, target_repo, match_head_commit=actual_head, auto=auto)
    res = run_gh(cmd, check=False)
    if res.stdout:
        _echo_masked(res.stdout)
    if res.returncode != 0:
        if res.stderr:
            _echo_masked(res.stderr, err=True)
        raise typer.Exit(res.returncode)
