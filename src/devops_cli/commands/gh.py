"""GitHub Views, Projects, Milestones, and Labels management command group."""

from __future__ import annotations

import datetime
import json
import logging
import re
import urllib.parse
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, BinaryIO

import typer

from devops_cli.commands.pr import app as pr_app
from devops_cli.commands.pr import post_github_comment
from devops_cli.config.constants import (
    CONST_GH_MILESTONE_STATE_ALL,
    CONST_GH_MILESTONE_STATE_FILTERS,
    CONST_OUTPUT_FORMAT_TABLE,
    CONST_PROJECT_WORKFLOW_EXPECTATIONS,
)
from devops_cli.config.defaults import (
    DEFAULT_GH_API_PAGINATE_TIMEOUT_SECONDS,
    DEFAULT_GH_LABEL_LIST_LIMIT,
    DEFAULT_GH_REST_PER_PAGE,
    DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS,
    DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    DEFAULT_PROJECT_METRICS_RELEASE_LIMIT,
)
from devops_cli.core.cli import new_typer
from devops_cli.core.passthrough import (
    get_passthrough_entry,
    owner_repo_option_callback,
    record_duplicate_close,
    require_duplicate_close_slot,
    require_passthrough_write_access,
    validate_gh_api_request,
)
from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.git.branch_form import issue_of_branch
from devops_cli.github.app_token import TokenApp
from devops_cli.github.client import GhCliClient
from devops_cli.github.gh_passthrough import (
    org_list_args,
    plan_gh_command,
    repo_archive_args,
    repo_autolink_create_args,
    repo_autolink_delete_args,
    repo_autolink_list_args,
    repo_autolink_view_args,
    repo_deploy_key_add_args,
    repo_deploy_key_delete_args,
    repo_deploy_key_list_args,
    repo_edit_args,
    repo_list_args,
    repo_rename_args,
    repo_view_args,
    ruleset_check_args,
    ruleset_list_args,
    ruleset_view_args,
    variable_delete_args,
    variable_get_args,
    variable_list_args,
    variable_set_args,
)
from devops_cli.github.issues import (
    audit_issues_triage,
    get_issues_summary,
    issue_close_args,
    issue_create_args,
    issue_edit_args,
    issue_list_args,
    issue_reopen_args,
    issue_status_args,
    issue_transfer_args,
    issue_view_args,
    plan_issue_close,
    plan_issue_create,
    plan_issue_edit,
    plan_issue_list,
    plan_issue_reopen,
    plan_issue_status,
    plan_issue_transfer,
    plan_issue_view,
)
from devops_cli.github.labels import (
    audit_repository_labels,
    label_list_args,
    plan_label_list,
    sync_repository_labels,
)
from devops_cli.github.metrics import (
    LabelTaxonomyMetric,
    MilestoneMetric,
    ReleaseCadenceMetric,
    TrafficSummaryMetric,
    WorkflowRunMetric,
    collect_project_metrics_report,
    emit_project_metrics_telemetry,
)
from devops_cli.github.milestones import (
    MilestoneProgress,
    calculate_milestone_progress,
)
from devops_cli.github.pages import (
    get_pages_status,
    pages_status_requests,
    verify_pages_configuration,
)
from devops_cli.github.projects import (
    audit_project_drift,
    audit_project_requests,
    audit_remote_project_views,
    audit_views_requests,
    get_project_workflows,
    link_project_requests,
    link_project_to_repository,
    list_remote_projects,
    load_project_template,
    project_list_requests,
    project_template_path,
    project_workflows_requests,
    sync_remote_project_views,
    sync_views_requests,
)
from devops_cli.github.rate_limit_view import (
    format_rate_limit_rows,
    parse_rate_limit_payload,
)
from devops_cli.github.rate_limiter import get_github_rate_limiter, run_gh
from devops_cli.github.repo_ref import ServiceRow
from devops_cli.github.secrets import (
    plan_secret_list,
    secret_list_args,
    sync_repository_secrets,
)
from devops_cli.github.status import (
    gh_status_args,
    plan_gh_status,
)
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    print,
    print_error,
    print_info,
    print_panel,
    print_success,
    print_table,
    print_warning,
    write_stream,
)
from devops_cli.output.serialization import (
    SerializationFormat,
    TableJsonFormat,
    emit_serialized,
    resolve_format,
)
from devops_cli.roadmap.stores import store as roadmap_store
from devops_cli.roadmap.stores.store import GitHubState

logger = logging.getLogger(__name__)

# Every `devops gh` command reports a GitHub failure, an unauthenticated one included, as its
# error rather than a traceback.
app = new_typer(help=HELP.gh.app, no_args_is_help=True)
label_app = new_typer(help=HELP.gh.label_app, no_args_is_help=True)
milestones_app = new_typer(help=HELP.gh.milestones_app, no_args_is_help=True)
project_app = new_typer(help=HELP.gh.project_app, no_args_is_help=True)
views_app = new_typer(help=HELP.gh.views_app, no_args_is_help=True)
pages_app = new_typer(help=HELP.gh.pages_app, no_args_is_help=True)
issue_app = new_typer(help=HELP.gh.issue_app, no_args_is_help=True)
run_app = new_typer(help=HELP.gh.run_app, no_args_is_help=True)
secret_app = new_typer(help=HELP.gh.secret_app, no_args_is_help=True)
repo_app = new_typer(help=HELP.gh.repo_app, no_args_is_help=True)
repo_autolink_app = new_typer(help=HELP.gh.repo_autolink_app, no_args_is_help=True)
repo_deploy_key_app = new_typer(help=HELP.gh.repo_deploy_key_app, no_args_is_help=True)
ruleset_app = new_typer(help=HELP.gh.ruleset_app, no_args_is_help=True)
variable_app = new_typer(help=HELP.gh.variable_app, no_args_is_help=True)
org_app = new_typer(help=HELP.gh.org_app, no_args_is_help=True)

app.add_typer(label_app, name="label", help=HELP.gh.label_app)
app.add_typer(milestones_app, name="milestones", help=HELP.gh.milestones_app)
app.add_typer(project_app, name="project", help=HELP.gh.project_app)
app.add_typer(views_app, name="views", help=HELP.gh.views_app)
app.add_typer(pages_app, name="pages", help=HELP.gh.pages_app)
app.add_typer(issue_app, name="issue", help=HELP.gh.issue_app)
app.add_typer(run_app, name="run", help=HELP.gh.run_app)
app.add_typer(secret_app, name="secret", help=HELP.gh.secret_app)
app.add_typer(pr_app, name="pr", help=HELP.pr.app)
app.add_typer(repo_app, name="repo", help=HELP.gh.repo_app)
repo_app.add_typer(repo_autolink_app, name="autolink", help=HELP.gh.repo_autolink_app)
repo_app.add_typer(repo_deploy_key_app, name="deploy-key", help=HELP.gh.repo_deploy_key_app)
app.add_typer(ruleset_app, name="ruleset", help=HELP.gh.ruleset_app)
app.add_typer(variable_app, name="variable", help=HELP.gh.variable_app)
app.add_typer(org_app, name="org", help=HELP.gh.org_app)


def _resolve_repo(repo: str | None = None) -> str:
    """Resolve target repository string or discover from git origin."""
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    return target or "unknown/repo"


def labels_list_args(repo: str | None = None) -> list[str]:
    """Arguments for listing repository labels."""
    cmd = [
        "label",
        "list",
        "--json",
        "name,color,description",
        "--limit",
        str(DEFAULT_GH_LABEL_LIST_LIMIT),
    ]
    if repo:
        cmd.extend(["--repo", repo])
    return cmd


def labels_list_requests(repo: str | None = None) -> list[PlannedRequest]:
    """Planned requests for listing repository labels."""
    from devops_cli.roadmap.request_plan import planned_gh

    args = labels_list_args(repo)
    return [planned_gh(args, f"repos/{repo or '<repo>'}/labels")]


def _get_repo_labels(repo: str | None = None) -> list[dict[str, Any]]:
    """Retrieve repository labels via the gh CLI; none when gh cannot list them."""
    cmd = labels_list_args(repo)
    res = run_gh(cmd, check=False, quiet=True)
    if res.returncode == 0 and res.stdout.strip():
        try:
            return json.loads(res.stdout)  # type: ignore[no-any-return]
        except json.JSONDecodeError as exc:
            logger.debug("Failed to decode JSON from gh label list: %s", exc)
    return []


def audit_labels_args(repo: str | None = None, limit: int = 30) -> list[str]:
    """Arguments for retrieving open pull requests for taxonomy auditing."""
    cmd = [
        "pr",
        "list",
        "--state",
        "open",
        "--limit",
        str(limit),
        "--json",
        "number,title,labels",
    ]
    if repo:
        cmd.extend(["--repo", repo])
    return cmd


def audit_labels_requests(repo: str | None = None, limit: int = 30) -> list[PlannedRequest]:
    """Planned requests for auditing repository taxonomy labels."""
    from devops_cli.roadmap.request_plan import planned_gh

    args = audit_labels_args(repo, limit=limit)
    return [planned_gh(args, f"repos/{repo or '<repo>'}/pulls")]


def _get_repo_prs(repo: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
    """Retrieve open pull requests for taxonomy auditing."""
    cmd = audit_labels_args(repo, limit=limit)
    res = run_gh(cmd, check=False, quiet=True)
    if res.returncode == 0 and res.stdout.strip():
        try:
            return json.loads(res.stdout)  # type: ignore[no-any-return]
        except json.JSONDecodeError:
            pass
    return []


# =============================================================================
# Labels Subcommands
# =============================================================================


@label_app.command("list", help=HELP.gh.label_list)
@dry_run_class("request-plan")
def list_labels(
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    search: Annotated[
        str | None, typer.Option("--search", "-S", help="Search label names and descriptions")
    ] = None,
    sort: Annotated[
        str | None, typer.Option("--sort", help="Sort fetched labels: created or name")
    ] = None,
    order: Annotated[
        str | None, typer.Option("--order", help="Order of labels returned: asc or desc")
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", "-L", min=1, help="Maximum number of labels to fetch")
    ] = DEFAULT_GH_REST_PER_PAGE,
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List repository labels via gh label list."""
    if dry_run or is_dry_run():
        planned = plan_label_list(
            repo=repo,
            search=search,
            sort=sort,
            order=order,
            limit=limit,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
        )
        render_request_plan("Plan for gh label list", planned)
        return
    _run_gh_passthrough(
        label_list_args(
            repo=repo,
            search=search,
            sort=sort,
            order=order,
            limit=limit,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
        )
    )


@label_app.command("sync")
@dry_run_class("request-plan")
def sync_labels(
    file: Annotated[
        Path,
        typer.Option("--file", "-f", help="Path to declarative labels.yml file"),
    ] = Path(".github/labels.yml"),
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Preview label reconciliation without making changes"),
    ] = False,
) -> None:
    """Synchronize repository labels with the workflow labels and the declarative YAML schema."""
    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.github.labels import (
        load_issue_form_labels,
        load_label_file,
        validate_removed_labels,
    )
    from devops_cli.roadmap.workflow_labels import with_workflow_labels

    target_repo = _resolve_repo(repo)
    try:
        raw_specs, removed = load_label_file(file)
        desired = with_workflow_labels(raw_specs)
        issue_form_labels = load_issue_form_labels(file.parent / "ISSUE_TEMPLATE")
        validate_removed_labels(removed, desired, issue_form_labels)
    except (ValidationError, Exception) as exc:
        print_error(f"Failed to load labels schema: {exc}")
        raise typer.Exit(1) from exc

    if dry_run or is_dry_run():
        from devops_cli.github.labels import sync_labels_requests

        planned = sync_labels_requests(target_repo, desired, removed=removed)
        render_request_plan(f"Plan for synchronizing labels in {target_repo}", planned)
        return

    try:
        result = sync_repository_labels(
            GhCliClient(target_repo),
            target_repo,
            desired,
            dry_run=dry_run,
            removed=removed,
            issue_form_labels=issue_form_labels,
        )
    except GitHubOperationError as exc:
        print_error(f"Label sync failed for {target_repo}: {exc}", safe=True)
        raise typer.Exit(1) from exc
    mode_text = "[status.warn][DRY RUN][/status.warn] " if result.dry_run else ""
    print_success(
        f"{mode_text}Label sync complete for {target_repo}: "
        f"{result.created_count} to create, {result.updated_count} to update, "
        f"{result.deleted_count} deleted, {result.unchanged_count} unchanged "
        f"(before: {result.before_count}, after: {result.after_count})."
    )


@label_app.command("audit")
@dry_run_class("request-plan")
def audit_labels(
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Audit open pull requests for mandatory type/ and scope/ taxonomy labels."""
    target_repo = _resolve_repo(repo)
    if dry_run or is_dry_run():
        planned = audit_labels_requests(target_repo)
        render_request_plan(f"Plan for taxonomy labels audit in {target_repo}", planned)
        return
    prs = _get_repo_prs(repo)
    findings = audit_repository_labels(prs)

    if not findings:
        print_success("All open pull requests comply with taxonomy labeling standards!")
        return

    columns = ["PR #", "PR Title", "Taxonomy Issue"]
    rows = [[f"#{f.pr_number}", f.title, f.issue] for f in findings]
    print_table("Pull Request Taxonomy Audit Findings", columns, rows)


# =============================================================================
# Milestones Subcommands
# =============================================================================


@contextmanager
def _exit_on_roadmap_error(action: str) -> Iterator[None]:
    """Report a refused or failed roadmap store call as `action` failing, and exit 1."""
    try:
        yield
    except DevOpsCLIError as exc:
        print_error(f"{action}: {exc}", safe=True)
        raise typer.Exit(1) from exc


def _parse_milestone_edits(
    state: str | None, due_on: str | None
) -> tuple[GitHubState | None, datetime.date | None]:
    """The `--state` and `--due-date` values as the store takes them, exiting 1 on a bad value."""
    try:
        return (
            GitHubState(state) if state else None,
            datetime.date.fromisoformat(due_on) if due_on else None,
        )
    except ValueError as exc:
        print_error(f"Invalid --state or --due-date: {exc}", safe=True)
        raise typer.Exit(1) from exc


def _progress_row(prog: MilestoneProgress) -> list[str]:
    return [
        str(prog.number),
        prog.title,
        prog.state.upper(),
        f"{prog.percent_complete:.1f}%",
        str(prog.open_issues),
        str(prog.closed_issues),
        prog.due_on or "—",
    ]


@milestones_app.command("list")
@dry_run_class("request-plan")
def list_milestones(
    state: Annotated[
        str, typer.Option("--state", "-s", help="Milestone state filter (open, closed or all)")
    ] = CONST_GH_MILESTONE_STATE_ALL,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List every milestone, by due date and then by number, with its issue completion rate."""
    if state not in CONST_GH_MILESTONE_STATE_FILTERS:
        print_error(f"Unsupported state '{state}'. Supported states: open, closed, all.")
        raise typer.Exit(1)
    target_repo = _resolve_repo(repo)
    if dry_run or is_dry_run():
        from devops_cli.roadmap.request_plan import milestones_list_requests

        planned = milestones_list_requests(target_repo)
        render_request_plan(f"Plan for listing milestones in {target_repo}", planned)
        return
    with _exit_on_roadmap_error(f"Failed to list milestones in {target_repo}"):
        milestones = roadmap_store.get_roadmap_store(target_repo).milestones()
    shown = [m for m in milestones if state in (CONST_GH_MILESTONE_STATE_ALL, m.state)]
    if not shown:
        print_info("No milestones found in repository.")
        return

    columns = ["Number", "Milestone", "State", "Progress", "Open", "Closed", "Due Date"]
    rows = [_progress_row(calculate_milestone_progress(milestone)) for milestone in shown]
    print_table("Milestones", columns, rows)


MilestoneArgument = Annotated[str, typer.Argument(help=HELP.gh.milestone_name)]


@milestones_app.command("status")
@dry_run_class("request-plan")
def status_milestone(
    name: MilestoneArgument,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Inspect detailed progress and issue health for a specific milestone."""
    target_repo = _resolve_repo(repo)
    if dry_run or is_dry_run():
        from devops_cli.roadmap.request_plan import milestones_status_requests

        planned = milestones_status_requests(target_repo)
        render_request_plan(f"Plan for milestone '{name}' status in {target_repo}", planned)
        return
    with _exit_on_roadmap_error(f"Failed to read milestone '{name}' in {target_repo}"):
        matched = roadmap_store.get_roadmap_store(target_repo).milestone(name)
    if matched is None:
        print_error(f"Milestone '{name}' not found in repository.")
        raise typer.Exit(1)

    prog = calculate_milestone_progress(matched)
    print_panel(
        f"Number: {prog.number}\n"
        f"Title: {prog.title}\n"
        f"State: {prog.state.upper()}\n"
        f"Completion: {prog.percent_complete:.1f}%\n"
        f"Open Issues / PRs: {prog.open_issues}\n"
        f"Closed Issues / PRs: {prog.closed_issues}\n"
        f"Total Tracked: {prog.total_issues}\n"
        f"Due Date: {prog.due_on or 'Not specified'}",
        title=f"Milestone Status — {prog.title}",
    )


@milestones_app.command("close", help=HELP.gh.milestones_close)
@dry_run_class("request-plan")
def close_milestone(
    name: MilestoneArgument,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Close the milestone with the given title or number."""
    target_repo = _resolve_repo(repo)
    if dry_run or is_dry_run():
        from devops_cli.roadmap.request_plan import milestones_close_requests

        planned = milestones_close_requests(target_repo, name)
        render_request_plan(f"Plan for closing milestone '{name}' in {target_repo}", planned)
        return
    with _exit_on_roadmap_error(f"Failed to close milestone '{name}' in {target_repo}"):
        roadmap_store.get_roadmap_store(target_repo).close_milestone(name)
    print_success(f"Successfully closed milestone '{name}' in {target_repo}.")


@milestones_app.command("edit", help=HELP.gh.milestones_edit)
@dry_run_class("request-plan")
def edit_milestone_cmd(
    name: MilestoneArgument,
    title: Annotated[
        str | None,
        typer.Option("--title", "-t", help="New milestone title"),
    ] = None,
    description: Annotated[
        str | None,
        typer.Option("--description", "-d", help="New milestone description"),
    ] = None,
    state: Annotated[
        str | None,
        typer.Option("--state", "-s", help="New state (open or closed)"),
    ] = None,
    due_on: Annotated[
        str | None,
        typer.Option("--due-date", help="ISO due date (YYYY-MM-DD)"),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Edit an existing milestone's title, description, state, or due date; nothing else changes."""
    if all(change is None for change in (title, description, state, due_on)):
        print_warning("No changes specified.")
        return

    new_state, new_due_on = _parse_milestone_edits(state, due_on)
    target_repo = _resolve_repo(repo)
    if dry_run or is_dry_run():
        from devops_cli.roadmap.request_plan import milestones_edit_requests

        fields: list[tuple[str, str]] = []
        if title is not None:
            fields.append(("title", title))
        if description is not None:
            fields.append(("description", description))
        if state is not None and new_state is not None:
            state_val = new_state.value if hasattr(new_state, "value") else str(new_state)
            fields.append(("state", state_val))
        if due_on is not None and new_due_on is not None:
            fields.append(("due_on", new_due_on.isoformat()))
        planned = milestones_edit_requests(target_repo, name, fields)
        render_request_plan(f"Plan for editing milestone '{name}' in {target_repo}", planned)
        return
    with _exit_on_roadmap_error(f"Failed to update milestone '{name}' in {target_repo}"):
        roadmap_store.get_roadmap_store(target_repo).edit_milestone(
            name, title=title, description=description, due_on=new_due_on, state=new_state
        )
    print_success(f"Milestone '{name}' updated successfully in {target_repo}.")


# =============================================================================
# Project Subcommands
# =============================================================================


@project_app.command("status")
@dry_run_class("no-external-request")
def status_project(
    template_file: Annotated[
        Path | None,
        typer.Option("--template", "-t", help=HELP.gh.project_template_file),
    ] = None,
) -> None:
    """Inspect the declarative GitHub Projects v2 template structure and views."""
    template = load_project_template(template_file)
    print_panel(
        f"Project Name: {template.name}\n"
        f"Short Name: {template.short_name}\n"
        f"Custom Fields ({len(template.fields)}): {', '.join(f.name for f in template.fields)}\n"
        f"Configured Views ({len(template.views)}): {', '.join(v.name for v in template.views)}",
        title="GitHub Projects v2 Configuration",
    )


def _resolve_project_number(owner: str, target_repo: str, project_number: int | None) -> int:
    """Return the board number given, or the template board's, never a guessed one."""
    if project_number:
        return project_number
    from devops_cli.github.projects import find_project_by_template, load_project_template

    template = load_project_template()
    number = find_project_by_template(owner, target_repo, template)
    if number is None:
        print_error(
            f"No project board named '{template.name}' found for {owner}; "
            "pass --project-number to choose one."
        )
        raise typer.Exit(1)
    return number


@project_app.command("link", help=HELP.gh.project_link)
@dry_run_class("request-plan")
def link_project(
    project_number: Annotated[int, typer.Argument(help="GitHub Projects v2 board number")],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Link a GitHub Projects v2 board to the repository."""
    target_repo = repo or _resolve_repo()
    owner = target_repo.split("/")[0] if "/" in target_repo else "@me"
    repo_name = target_repo.split("/")[1] if "/" in target_repo else target_repo
    if dry_run or is_dry_run():
        planned = link_project_requests(project_number, owner, repo_name)
        render_request_plan(f"Plan for linking project #{project_number} to {target_repo}", planned)
        return
    ok = link_project_to_repository(project_number, owner, repo_name)
    if ok:
        print_success(f"Linked project #{project_number} to {target_repo}.")
    else:
        print_error(f"Failed to link project #{project_number} to {target_repo}.")
        raise typer.Exit(1)


workflows_app = new_typer(help=HELP.gh.project_workflows_app, no_args_is_help=True)
project_app.add_typer(workflows_app, name="workflows")


@workflows_app.command("list", help=HELP.gh.project_workflows_list)
@dry_run_class("request-plan")
def list_project_workflows(
    project_number: Annotated[
        int | None,
        typer.Option("--project-number", "-n", help="GitHub Projects v2 board number"),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.options.json_output)] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List built-in project workflows, enabled statuses, and configuration links."""
    target_repo = repo or _resolve_repo()
    owner = target_repo.split("/")[0] if "/" in target_repo else "@me"
    if dry_run or is_dry_run():
        proj_num = project_number if project_number is not None else 1
        planned = project_workflows_requests(proj_num, owner, repo=target_repo)
        resolved = resolve_format(output_format, json_output=json_output)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in planned]}, resolved)
            return
        render_request_plan(f"Plan for listing workflows of project #{proj_num} ({owner})", planned)
        return
    proj_num = _resolve_project_number(owner, target_repo, project_number)

    workflows = get_project_workflows(proj_num, owner, repo=target_repo)
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(workflows, resolved)
        return

    if not workflows:
        print_info(f"No built-in workflows found for project #{proj_num} ({owner}).")
        return

    columns = ["#", "Workflow Name", "Status", "Expected Configuration"]
    rows = [
        [
            str(w["number"]),
            w["name"],
            "[status.ok]✓ Enabled[/status.ok]"
            if w["enabled"]
            else "[status.warn]○ Disabled[/status.warn]",
            CONST_PROJECT_WORKFLOW_EXPECTATIONS.get(w["name"], "[muted]not required[/muted]"),
        ]
        for w in workflows
    ]
    print_table(f"Built-In Automations (Project #{proj_num})", columns, rows)
    _report_workflow_gaps(workflows, proj_num)


def _report_workflow_gaps(workflows: list[dict[str, Any]], proj_num: int) -> None:
    """Name the workflows the task flow depends on that the board has switched off.

    These cannot be enabled from here. GitHub's GraphQL API offers `deleteProjectV2Workflow`
    and no counterpart that creates or enables one, so a board owner sets them in the web
    UI. Reporting the gap precisely is the most the CLI can do, and leaving it unreported
    is why a board silently stops tracking what it is supposed to track.
    """
    expected = [w for w in workflows if w["name"] in CONST_PROJECT_WORKFLOW_EXPECTATIONS]
    missing = [w for w in expected if not w["enabled"]]
    if not missing:
        print_success(f"Every expected automation is enabled on project #{proj_num}.")
        return

    print_warning(
        f"{len(missing)} of {len(expected)} expected automations are disabled. Items will "
        f"not change status on their own."
    )
    for workflow in missing:
        print_info(
            f"  {workflow['name']} -> {CONST_PROJECT_WORKFLOW_EXPECTATIONS[workflow['name']]}"
        )
    print_info(f"Enable them at: {missing[0]['url']}")


@project_app.command("list", help=HELP.gh.project_list)
@dry_run_class("request-plan")
def list_projects(
    owner: Annotated[
        str | None, typer.Option("--owner", "-o", help="Target user or organization")
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List available GitHub Projects v2 boards."""
    resolved_owner = owner or _resolve_repo().split("/")[0]
    if dry_run or is_dry_run():
        planned = project_list_requests(resolved_owner)
        render_request_plan(f"Plan for listing projects of {resolved_owner}", planned)
        return
    projects = list_remote_projects(resolved_owner)
    if not projects:
        print_info(f"No GitHub Projects v2 boards found for owner '{resolved_owner}'.")
        return
    columns = ["#", "Project Title", "State", "ID", "URL"]
    rows = [[str(p["number"]), p["title"], p["state"].upper(), p["id"], p["url"]] for p in projects]
    print_table(f"GitHub Projects v2 Boards ({resolved_owner})", columns, rows)


@project_app.command("audit", help=HELP.gh.project_audit)
@dry_run_class("request-plan")
def audit_project(
    template_file: Annotated[
        Path | None,
        typer.Option("--template", "-t", help=HELP.gh.project_template_file),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Audit project board health and alignment against standardized template."""
    target_repo = repo or _resolve_repo()
    owner = target_repo.split("/")[0] if "/" in target_repo else "@me"
    repo_name = target_repo.split("/")[1] if "/" in target_repo else target_repo
    template = load_project_template(template_file)
    if dry_run or is_dry_run():
        planned = audit_project_requests(owner, repo_name, template)
        render_request_plan(f"Plan for auditing project drift ({owner}/{repo_name})", planned)
        return
    res = audit_project_drift(owner, repo_name, template)
    if not res.get("project_found"):
        print_warning(f"No active project board found for repository '{target_repo}'.")
        return
    proj_num = res.get("project_number")
    status_str = (
        "[status.ok]COMPLIANT[/status.ok]"
        if res.get("views_compliant")
        else "[status.warn]DRIFT DETECTED[/status.warn]"
    )
    print_panel(
        f"Project #{proj_num} Status: {status_str}\n"
        f"Matching Views: {', '.join(res.get('matching_views', [])) or 'none'}\n"
        f"Missing Views: {', '.join(res.get('missing_views', [])) or 'none'}",
        title="Project Board Audit",
    )


@project_app.command("template")
@dry_run_class("no-external-request")
def show_template(
    template_file: Annotated[
        Path | None,
        typer.Option("--template", "-t", help=HELP.gh.project_template_file),
    ] = None,
) -> None:
    """Display the raw GitHub Projects v2 declarative JSON template."""
    path = project_template_path(template_file)
    load_project_template(path)
    print(path.read_text(encoding="utf-8"))


# =============================================================================
# Views Subcommands
# =============================================================================


@views_app.command("list")
@dry_run_class("no-external-request")
def list_views(
    template_file: Annotated[
        Path | None,
        typer.Option("--template", "-t", help=HELP.gh.project_template_file),
    ] = None,
) -> None:
    """List all standardized GitHub Projects v2 views configured for this workspace."""
    template = load_project_template(template_file)
    columns = ["View Name", "Layout", "Group By", "Visible Fields", "Description"]
    rows = [
        [
            v.name,
            v.layout.upper(),
            v.group_by or "—",
            ", ".join(v.visible_fields),
            v.description,
        ]
        for v in template.views
    ]
    print_table("GitHub Projects v2 Standardized Views", columns, rows)


@views_app.command("spec")
@dry_run_class("no-external-request")
def spec_views(
    template_file: Annotated[
        Path | None,
        typer.Option("--template", "-t", help=HELP.gh.project_template_file),
    ] = None,
) -> None:
    """Output JSON schema specification for all configured project views."""
    template = load_project_template(template_file)
    views_dicts = [v.model_dump() for v in template.views]
    print(json.dumps(views_dicts, indent=2))


def _display_issues_saved_views(target_repo: str) -> None:
    """Output reference URLs for GitHub Issues saved views."""
    columns = ["View Name", "Issues Filter Query", "Direct Link"]
    views_specs = [
        ("Sprint Kanban", "is:issue state:open milestone:current"),
        (
            "Triage & Quality Table",
            "is:issue state:open label:status/new,status/blocked,type/bug",
        ),
        ("Roadmap Timeline", "is:issue state:open sort:milestone-desc"),
        ("Value vs Effort Priority Matrix", "is:issue state:open sort:priority-desc"),
    ]
    rows = [
        [
            name,
            query,
            f"https://github.com/{target_repo}/issues?q={urllib.parse.quote_plus(query)}",
        ]
        for name, query in views_specs
    ]
    print_table(
        f"Repository Issues Views (Save via https://github.com/{target_repo}/issues/views)",
        columns,
        rows,
    )


@views_app.command("sync", help=HELP.gh.views_sync)
@dry_run_class("request-plan")
def sync_views(
    template_file: Annotated[
        Path | None,
        typer.Option("--template", "-t", help=HELP.gh.project_template_file),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Synchronize standardized views with remote GitHub Projects v2 board."""
    target_repo = repo or _resolve_repo()
    owner = target_repo.split("/")[0] if "/" in target_repo else "@me"
    repo_name = target_repo.split("/")[1] if "/" in target_repo else target_repo
    template = load_project_template(template_file)

    if dry_run or is_dry_run():
        planned = sync_views_requests(owner, repo_name, template)
        render_request_plan(f"Plan for syncing project views ({owner}/{repo_name})", planned)
        _display_issues_saved_views(target_repo)
        return

    try:
        res = sync_remote_project_views(owner, repo_name, template)
        proj_num = res.get("project_number")
        if proj_num:
            print_success(
                f"Project #{proj_num} views synchronized: "
                f"{len(res.get('existing', []))} existing, {len(res.get('created', []))} created "
                f"({', '.join(res.get('views', []))})."
            )
        else:
            print_warning(f"Could not sync views: {res.get('status', 'Project not found')}")
    except Exception as exc:  # noqa: BLE001
        print_warning(f"Views sync skipped or failed: {exc}", safe=True)

    _display_issues_saved_views(target_repo)


@views_app.command("audit", help=HELP.gh.views_audit)
@dry_run_class("request-plan")
def audit_views(
    template_file: Annotated[
        Path | None,
        typer.Option("--template", "-t", help=HELP.gh.project_template_file),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Audit remote project views against standardized view template specifications."""
    target_repo = repo or _resolve_repo()
    owner = target_repo.split("/")[0] if "/" in target_repo else "@me"
    repo_name = target_repo.split("/")[1] if "/" in target_repo else target_repo
    template = load_project_template(template_file)
    if dry_run or is_dry_run():
        planned = audit_views_requests(owner, repo_name, template)
        render_request_plan(f"Plan for auditing project views ({owner}/{repo_name})", planned)
        return
    res = audit_remote_project_views(owner, repo_name, template)
    if not res.get("project_number"):
        print_warning(f"No linked project board found for repository '{target_repo}'.")
        return
    columns = ["View Name", "Required", "Remote Status"]
    matching = set(res.get("matching_views", []))
    rows = [
        [
            v.name,
            "YES",
            "[status.ok]FOUND[/status.ok]"
            if v.name in matching
            else "[status.error]MISSING[/status.error]",
        ]
        for v in template.views
    ]
    print_table(f"Project Views Compliance (Project #{res.get('project_number')})", columns, rows)


# =============================================================================
# GitHub Pages Subcommands
# =============================================================================


@pages_app.command("status", help=HELP.gh.pages_status)
@dry_run_class("request-plan")
def pages_status_cmd(
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Inspect GitHub Pages deployment status, URL, build type, and HTTPS enforcement."""
    target_repo = repo or _resolve_repo()
    if dry_run or is_dry_run():
        planned = pages_status_requests(target_repo)
        render_request_plan(f"Plan for checking GitHub Pages status ({target_repo})", planned)
        return
    info = get_pages_status(target_repo)
    if not info:
        print_warning(
            f"Repository '{target_repo}' does not have GitHub Pages enabled or published."
        )
        return
    https_badge = (
        "[status.ok]ENFORCED[/status.ok]"
        if info.https_enforced
        else "[status.warn]DISABLED[/status.warn]"
    )
    # GitHub keeps `source` for a workflow build but does not use it, so only a legacy build
    # names its source branch (#5212).
    source = {
        "legacy": f"Source Branch: {info.branch or '—'} (path: {info.path or '—'})\n",
        "workflow": "Source: a GitHub Actions workflow deploys the site\n",
    }.get(info.build_type or "", "")
    print_panel(
        f"Deployment Status: [bold][accent]{info.status.upper()}[/accent][/bold]\n"
        f"Site URL: [link={info.html_url}]{info.html_url}[/link]\n"
        f"{source}"
        f"Build Type: {info.build_type or '—'}\n"
        f"HTTPS Enforced: {https_badge}\n"
        f"Custom Domain: {info.cname or '—'}",
        title=f"GitHub Pages Status ({target_repo})",
    )


@pages_app.command("verify", help=HELP.gh.pages_verify)
@dry_run_class("no-external-request")
def pages_verify_cmd(
    root_dir: Annotated[
        Path,
        typer.Option("--dir", "-d", help="Path to project root directory"),
    ] = Path("."),
) -> None:
    """Verify local repository readiness for GitHub Pages publishing."""
    valid, diagnostics = verify_pages_configuration(root_dir)
    for diag in diagnostics:
        if diag.startswith("✓"):
            print_success(diag)
        else:
            print_error(diag)
    if not valid:
        raise typer.Exit(1)
    print_success("GitHub Pages local configuration is 100% compliant.")


# =============================================================================
# GitHub Issues Subcommands
# =============================================================================


def _run_gh_passthrough(
    cmd: list[str], *, max_retries: int = 2, timeout: float | None = None
) -> None:
    """Execute a `gh` command and print its masked stdout, stderr, and exit code unchanged."""
    from devops_cli.security.sanitizer import mask_secrets

    kwargs: dict[str, Any] = {"check": False, "max_retries": max_retries}
    if timeout is not None:
        kwargs["timeout"] = timeout
    res = run_gh(cmd, **kwargs)
    if res.stdout:
        write_stream(mask_secrets(res.stdout), stream="stdout")
    if res.stderr:
        write_stream(mask_secrets(res.stderr), stream="stderr")
    if res.returncode != 0:
        raise typer.Exit(res.returncode)


def _dispatch_gh_passthrough(
    tool_path: str,
    *,
    title: str,
    target: str,
    dry_run: bool,
    build_argv: Callable[[], list[str]],
) -> None:
    """Enforce agent write guard before building requests or dry-run plans, then preview or run `gh`."""
    require_passthrough_write_access(tool_path)
    argv = build_argv()
    if dry_run or is_dry_run():
        render_request_plan(title, plan_gh_command(argv, target))
        return
    entry = get_passthrough_entry(tool_path)
    _run_gh_passthrough(argv, max_retries=0 if entry.mode == "write" else 2)


@issue_app.command("list", help=HELP.gh.issue_list)
@dry_run_class("request-plan")
def issues_list_cmd(
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    state: Annotated[
        str, typer.Option("--state", "-s", help="Issue state: open, closed, all")
    ] = "open",
    author: Annotated[
        str | None, typer.Option("--author", "-A", help="Filter by author login")
    ] = None,
    assignee: Annotated[
        str | None, typer.Option("--assignee", "-a", help="Filter by assignee login")
    ] = None,
    mention: Annotated[
        str | None, typer.Option("--mention", help="Filter by mentioned user")
    ] = None,
    app: Annotated[str | None, typer.Option("--app", help="Filter by GitHub App author")] = None,
    issue_type: Annotated[str | None, typer.Option("--type", help="Filter by issue type")] = None,
    milestone: Annotated[
        str | None, typer.Option("--milestone", "-m", help="Filter by milestone")
    ] = None,
    label: Annotated[
        list[str] | None, typer.Option("--label", "-l", help="Filter by label")
    ] = None,
    search: Annotated[
        str | None, typer.Option("--search", "-S", help="Search issues with query")
    ] = None,
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", "-L", min=1, help="Maximum number of issues to fetch")
    ] = 30,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List repository issues via gh issue list."""
    if dry_run or is_dry_run():
        planned = plan_issue_list(
            repo=repo,
            state=state,
            author=author,
            assignee=assignee,
            mention=mention,
            app=app,
            issue_type=issue_type,
            milestone=milestone,
            label=label,
            search=search,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
            limit=limit,
        )
        render_request_plan("Planned requests for devops gh issue list:", planned)
        return
    _run_gh_passthrough(
        issue_list_args(
            repo=repo,
            state=state,
            author=author,
            assignee=assignee,
            mention=mention,
            app=app,
            issue_type=issue_type,
            milestone=milestone,
            label=label,
            search=search,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
            limit=limit,
        )
    )


@issue_app.command("view", help=HELP.gh.issue_view)
@dry_run_class("request-plan")
def issues_view_cmd(
    number: Annotated[int, typer.Argument(min=1, help="Issue number.")],
    comments: Annotated[bool, typer.Option("--comments", "-c", help="View issue comments")] = False,
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """View one issue via gh issue view."""
    if dry_run or is_dry_run():
        planned = plan_issue_view(
            number,
            comments=comments,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
            repo=repo,
        )
        render_request_plan(f"Plan for viewing issue #{number}", planned)
        return
    _run_gh_passthrough(
        issue_view_args(
            number,
            comments=comments,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
            repo=repo,
        )
    )


@issue_app.command("create", help=HELP.gh.issue_create)
@dry_run_class("request-plan")
def issues_create_cmd(
    title: Annotated[str | None, typer.Option("--title", "-t", help="Issue title")] = None,
    body: Annotated[str | None, typer.Option("--body", "-b", help="Issue description")] = None,
    body_file: Annotated[
        str | None, typer.Option("--body-file", "-F", help="Read body text from file")
    ] = None,
    assignee: Annotated[
        list[str] | None, typer.Option("--assignee", "-a", help="Assignees by login (repeatable)")
    ] = None,
    milestone: Annotated[
        str | None, typer.Option("--milestone", "-m", help="Target milestone")
    ] = None,
    label: Annotated[
        list[str] | None, typer.Option("--label", "-l", help="Taxonomy label (repeatable)")
    ] = None,
    project: Annotated[
        list[str] | None, typer.Option("--project", "-p", help="Linked project title (repeatable)")
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Create a new issue via gh issue create."""
    if body is not None and body_file is not None:
        raise typer.BadParameter(
            "Provide either --body or --body-file.",
            param_hint="'--body' / '--body-file'",
        )
    if dry_run or is_dry_run():
        planned = plan_issue_create(
            title=title,
            body=body,
            body_file=body_file,
            assignees=assignee,
            milestone=milestone,
            labels=label,
            projects=project,
            repo=repo,
        )
        render_request_plan("Planned requests for devops gh issue create:", planned)
        return
    _run_gh_passthrough(
        issue_create_args(
            title=title,
            body=body,
            body_file=body_file,
            assignees=assignee,
            milestone=milestone,
            labels=label,
            projects=project,
            repo=repo,
        ),
        max_retries=0,
    )


@issue_app.command("triage", help=HELP.gh.issue_triage)
@dry_run_class("request-plan")
def issues_triage_cmd(
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Audit open issues for mandatory taxonomy labels and report open counts by label."""
    target_repo = repo or _resolve_repo()
    if dry_run or is_dry_run():
        from devops_cli.github.issues import issues_triage_requests

        planned = issues_triage_requests(target_repo)
        render_request_plan(f"Plan for issue triage in {target_repo}", planned)
        return
    # One store for the audit and the counts: each store lists every issue of the repository,
    # so a second store doubles the time and the memory of the command (#9765).
    store = roadmap_store.get_roadmap_store(target_repo)
    audit = audit_issues_triage(target_repo, store=store)
    summary = get_issues_summary(target_repo, store=store)
    columns = ["Metric", "Value", "Violating Issues"]
    rows = [
        ["Total Open Issues", str(audit.total_open), "—"],
        ["Taxonomy Compliant", f"{audit.valid_count} ({audit.compliance_rate}%)", "—"],
        [
            "Missing type/*",
            str(len(audit.issues_missing_type)),
            ", ".join(f"#{n}" for n in audit.issues_missing_type) or "None",
        ],
        [
            "Missing scope/*",
            str(len(audit.issues_missing_scope)),
            ", ".join(f"#{n}" for n in audit.issues_missing_scope) or "None",
        ],
        [
            "Awaiting Intake",
            str(len(audit.issues_awaiting_intake)),
            ", ".join(f"#{n}" for n in audit.issues_awaiting_intake) or "None",
        ],
    ]
    print_table(f"GitHub Issues Triage & Taxonomy Audit ({target_repo})", columns, rows)
    p_str = ", ".join(f"{k}: {v}" for k, v in sorted(summary.get("by_priority", {}).items()))
    t_str = ", ".join(f"{k}: {v}" for k, v in sorted(summary.get("by_type", {}).items()))
    m_str = ", ".join(f"{k}: {v}" for k, v in sorted(summary.get("by_milestone", {}).items()))
    count_rows = [
        ["Total Open", str(summary.get("total_open", 0))],
        ["By Priority", p_str or "none"],
        ["By Type", t_str or "none"],
        ["By Milestone", m_str or "none"],
    ]
    print_table(f"GitHub Issues Counts ({target_repo})", ["Category", "Breakdown"], count_rows)
    if audit.valid_count + len(audit.issues_awaiting_intake) < audit.total_open:
        print_warning("Triage audit detected issues missing required taxonomy labels.")
    if audit.issues_awaiting_intake:
        print_info(MESSAGES.roadmap.triage_awaiting_intake)


@issue_app.command("status", help=HELP.gh.issue_status)
@dry_run_class("request-plan")
def issues_status_cmd(
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Display issue status from gh issue status."""
    if dry_run or is_dry_run():
        planned = plan_issue_status(
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
            repo=repo,
        )
        render_request_plan("Plan for gh issue status", planned)
        return
    _run_gh_passthrough(
        issue_status_args(
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
            repo=repo,
        )
    )


@issue_app.command("edit", help=HELP.gh.issue_edit)
@dry_run_class("request-plan")
def edit_issue_cmd(
    number: Annotated[int, typer.Argument(min=1, help="Issue number to edit.")],
    title: Annotated[
        str | None,
        typer.Option("--title", "-t", help="New issue title."),
    ] = None,
    body: Annotated[
        str | None,
        typer.Option("--body", "-b", help="New issue body text."),
    ] = None,
    body_file: Annotated[
        str | None,
        typer.Option("--body-file", "-F", help="Read body text from file."),
    ] = None,
    milestone: Annotated[
        str | None,
        typer.Option("--milestone", "-m", help="Edit the milestone the issue belongs to by name."),
    ] = None,
    remove_milestone: Annotated[
        bool,
        typer.Option("--remove-milestone", help="Remove the milestone association from the issue."),
    ] = False,
    add_label: Annotated[
        list[str] | None,
        typer.Option("--add-label", help="Taxonomy label to attach (repeatable)."),
    ] = None,
    remove_label: Annotated[
        list[str] | None,
        typer.Option("--remove-label", help="Taxonomy label to detach (repeatable)."),
    ] = None,
    add_assignee: Annotated[
        list[str] | None,
        typer.Option("--add-assignee", help="Add assigned users by login (repeatable)."),
    ] = None,
    remove_assignee: Annotated[
        list[str] | None,
        typer.Option("--remove-assignee", help="Remove assigned users by login (repeatable)."),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Edit an existing GitHub issue via gh issue edit."""
    if body is not None and body_file is not None:
        raise typer.BadParameter(
            "Provide either --body or --body-file.",
            param_hint="'--body' / '--body-file'",
        )
    if not any(
        [
            title,
            body,
            body_file,
            milestone,
            remove_milestone,
            add_label,
            remove_label,
            add_assignee,
            remove_assignee,
        ]
    ):
        print_warning("No changes specified.")
        return
    if dry_run or is_dry_run():
        planned = plan_issue_edit(
            number,
            title=title,
            body=body,
            body_file=body_file,
            milestone=milestone,
            remove_milestone=remove_milestone,
            add_labels=add_label,
            remove_labels=remove_label,
            add_assignees=add_assignee,
            remove_assignees=remove_assignee,
            repo=repo,
        )
        render_request_plan(f"Planned requests for devops gh issue edit {number}:", planned)
        return
    _run_gh_passthrough(
        issue_edit_args(
            number,
            title=title,
            body=body,
            body_file=body_file,
            milestone=milestone,
            remove_milestone=remove_milestone,
            add_labels=add_label,
            remove_labels=remove_label,
            add_assignees=add_assignee,
            remove_assignees=remove_assignee,
            repo=repo,
        ),
        max_retries=0,
    )


class IssueCloseReason(StrEnum):
    """The reasons `devops gh issue close` takes, matching `gh issue close -r`."""

    COMPLETED = "completed"
    NOT_PLANNED = "not planned"
    DUPLICATE = "duplicate"


_DUPLICATE_NUM_RE = re.compile(r"#?([1-9]\d*)")
_DUPLICATE_REPO_RE = re.compile(
    r"(?:https?://github\.com/)?([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?:/issues/|#)([1-9]\d*)"
)


def _parse_duplicate_target(raw: str, *, current_repo: str | None) -> int:
    """Parse `--duplicate-of`, refusing targets in another repository (#8345)."""
    value = raw.strip()
    if match := _DUPLICATE_NUM_RE.fullmatch(value):
        return int(match.group(1))
    if match := _DUPLICATE_REPO_RE.fullmatch(value):
        other_repo, num = match.group(1), int(match.group(2))
        if current_repo and other_repo.lower() == current_repo.lower():
            return num
        print_error(
            f"Duplicate target '{raw}' names another repository; must be in the same repository."
        )
        raise typer.Exit(1)
    print_error(f"Invalid duplicate target '{raw}': expected an issue number in this repository.")
    raise typer.Exit(1)


def _gh_api_json(endpoint: str) -> Any:
    """Read a JSON payload from `gh api`, exiting 1 if the read fails."""
    res = run_gh(["api", endpoint], check=False, max_retries=0)
    if res.returncode != 0:
        detail = (res.stderr or res.stdout or "").strip() or f"gh api {endpoint} failed"
        print_error(detail)
        raise typer.Exit(1)
    try:
        return json.loads(res.stdout or "null")
    except ValueError:
        print_error(f"Invalid JSON returned for {endpoint}.")
        raise typer.Exit(1) from None


def _require_duplicate_close_limits(
    number: int,
    target_number: int,
    *,
    effective_comment: str,
    repo: str | None,
) -> None:
    """Validate all Part B safety limits before closing `number` as a duplicate (#8345)."""
    if target_number == number:
        print_error(f"Issue #{number} cannot be closed as a duplicate of itself.")
        raise typer.Exit(1)
    if f"#{target_number}" not in effective_comment:
        print_error(f"Duplicate close comment must name '#{target_number}'.")
        raise typer.Exit(1)
    try:
        require_duplicate_close_slot(number)
    except ValidationError as exc:
        print_error(str(exc))
        raise typer.Exit(1) from None

    target_repo = repo or ":owner/:repo"
    issue_data = _gh_api_json(f"repos/{target_repo}/issues/{number}")
    if not isinstance(issue_data, dict) or "pull_request" in issue_data:
        print_error(f"#{number} is not an issue of this repository.")
        raise typer.Exit(1)
    summary = issue_data.get("sub_issues_summary") or {}
    open_children = int(summary.get("total", 0) or 0) - int(summary.get("completed", 0) or 0)
    if open_children > 0:
        print_error(f"Issue #{number} has {open_children} open child issue(s).")
        raise typer.Exit(1)

    pulls = _gh_api_json(f"repos/{target_repo}/pulls?state=open&per_page=100")
    if isinstance(pulls, list) and any(
        issue_of_branch((pull.get("head") or {}).get("ref", "")) == number
        for pull in pulls
        if isinstance(pull, dict)
    ):
        print_error(f"Issue #{number} has an open pull request.")
        raise typer.Exit(1)

    original = _gh_api_json(f"repos/{target_repo}/issues/{target_number}")
    if not isinstance(original, dict) or "pull_request" in original:
        print_error(f"Duplicate target #{target_number} is not an issue of this repository.")
        raise typer.Exit(1)
    state = original.get("state")
    state_reason = original.get("state_reason")
    if state != "open" and not (state == "closed" and state_reason == "completed"):
        print_error(
            f"Duplicate target #{target_number} must be open or closed as completed (got {state}/{state_reason})."
        )
        raise typer.Exit(1)


@issue_app.command("close", help=HELP.gh.issue_close)
@dry_run_class("request-plan")
def issues_close_cmd(
    number: Annotated[int, typer.Argument(min=1, help=HELP.gh.issue_close_number)],
    reason: Annotated[
        IssueCloseReason, typer.Option("--reason", "-r", help=HELP.gh.issue_close_reason)
    ] = IssueCloseReason.COMPLETED,
    duplicate_of: Annotated[
        str | None,
        typer.Option("--duplicate-of", help=HELP.gh.issue_close_duplicate_of),
    ] = None,
    comment: Annotated[
        str | None,
        typer.Option("--comment", "-c", help=HELP.gh.issue_close_comment),
    ] = None,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.gh.issue_close_confirm)] = False,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.gh.issue_close_dry_run)] = False,
) -> None:
    """Close an issue via gh issue close (#5226, #8345)."""
    if reason is IssueCloseReason.DUPLICATE and not duplicate_of:
        print_error("--reason duplicate requires --duplicate-of <issue>.")
        raise typer.Exit(2)
    if reason is not IssueCloseReason.DUPLICATE and duplicate_of is not None:
        print_error("--duplicate-of requires --reason duplicate.")
        raise typer.Exit(2)

    if dry_run or is_dry_run():
        planned = plan_issue_close(
            number,
            reason=reason.value,
            duplicate_of=duplicate_of,
            comment=comment,
            repo=repo,
        )
        render_request_plan(f"Planned requests for devops gh issue close {number}:", planned)
        return

    if reason is IssueCloseReason.DUPLICATE and duplicate_of is not None:
        target_number = _parse_duplicate_target(duplicate_of, current_repo=repo)
        effective_comment = comment if comment is not None else f"Duplicate of #{target_number}."
        if not confirm:
            planned = plan_issue_close(
                number,
                reason=reason.value,
                duplicate_of=str(target_number),
                comment=effective_comment,
                repo=repo,
            )
            render_request_plan(f"Planned requests for devops gh issue close {number}:", planned)
            print_info("Plan only: pass --confirm to apply.")
            return
        _require_duplicate_close_limits(
            number, target_number, effective_comment=effective_comment, repo=repo
        )
        _run_gh_passthrough(
            issue_close_args(
                number,
                reason=reason.value,
                duplicate_of=str(target_number),
                comment=effective_comment,
                repo=repo,
            ),
            max_retries=0,
        )
        record_duplicate_close()
        return

    _run_gh_passthrough(
        issue_close_args(number, reason=reason.value, comment=comment, repo=repo),
        max_retries=0,
    )


@issue_app.command("reopen", help=HELP.gh.issue_reopen)
@dry_run_class("request-plan")
def issues_reopen_cmd(
    number: Annotated[int, typer.Argument(min=1, help=HELP.gh.issue_reopen_number)],
    comment: Annotated[
        str | None,
        typer.Option("--comment", "-c", help=HELP.gh.issue_reopen_comment),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Reopen a closed issue via gh issue reopen (#5226)."""
    if dry_run or is_dry_run():
        planned = plan_issue_reopen(number, comment=comment, repo=repo)
        render_request_plan(f"Planned requests for devops gh issue reopen {number}:", planned)
        return
    _run_gh_passthrough(issue_reopen_args(number, comment=comment, repo=repo), max_retries=0)


@issue_app.command("transfer", help=HELP.gh.issue_transfer)
@dry_run_class("request-plan")
def issues_transfer_cmd(
    number: Annotated[int, typer.Argument(min=1, help=HELP.gh.issue_transfer_number)],
    destination_repo: Annotated[str, typer.Argument(help=HELP.gh.issue_transfer_destination)],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Transfer an issue to another repository via gh issue transfer (#8465)."""
    if dry_run or is_dry_run():
        planned = plan_issue_transfer(number, destination_repo, repo=repo)
        render_request_plan(f"Planned requests for devops gh issue transfer {number}:", planned)
        return
    _run_gh_passthrough(issue_transfer_args(number, destination_repo, repo=repo), max_retries=0)


@issue_app.command("comment", help=HELP.gh.issue_comment)
@dry_run_class("request-plan")
def issues_comment_cmd(
    number: Annotated[int, typer.Argument(min=1, help=HELP.gh.issue_comment_number)],
    body: Annotated[
        str | None, typer.Option("--body", "-b", help=HELP.gh.issue_comment_body)
    ] = None,
    body_file: Annotated[
        str | None, typer.Option("--body-file", "-F", help=HELP.gh.issue_comment_body_file)
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.pr.target_repo, callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Post a comment on a GitHub issue."""
    post_github_comment(
        "issue",
        number,
        body=body,
        body_file=body_file,
        repo=repo,
        dry_run=dry_run,
    )


# =============================================================================
# Command: devops gh api
# =============================================================================


def _build_api_args(
    endpoint: str,
    *,
    method: str | None,
    paginate: bool,
    slurp: bool,
    jq: str | None,
    template: str | None,
    cache: str | None,
    extra_args: list[str],
) -> list[str]:
    """Assemble `gh api` CLI arguments forwarding native flags."""
    args = ["api", endpoint]
    if method:
        args.extend(["-X", method.upper()])
    for flag, enabled in (("--paginate", paginate), ("--slurp", slurp)):
        if enabled:
            args.append(flag)
    for flag, value in (("-q", jq), ("-t", template), ("--cache", cache)):
        if value is not None:
            args.extend([flag, value])
    if extra_args:
        args.extend(extra_args)
    return args


@app.command(
    "api",
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
    help=HELP.gh.api,
)
@dry_run_class("request-plan")
def api_cmd(
    ctx: typer.Context,
    endpoint: Annotated[
        str, typer.Argument(help="GitHub API endpoint (e.g. repos/:owner/:repo/issues)")
    ],
    method: Annotated[
        str | None,
        typer.Option("--method", "-X", help="HTTP method (GET, POST, PUT, DELETE, PATCH)"),
    ] = None,
    paginate: Annotated[
        bool,
        typer.Option("--paginate", help="Read every result page via gh api --paginate"),
    ] = False,
    slurp: Annotated[
        bool,
        typer.Option(
            "--slurp", help="Concatenate all pages from --paginate into a single JSON array"
        ),
    ] = False,
    jq: Annotated[
        str | None,
        typer.Option("--jq", "-q", help="Filter JSON output using a jq expression"),
    ] = None,
    template: Annotated[
        str | None,
        typer.Option("--template", "-t", help="Format JSON output using a Go template"),
    ] = None,
    cache: Annotated[
        str | None,
        typer.Option("--cache", help="Cache GET responses for a Go duration (e.g. 60m)"),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Execute a GitHub API request with quota-derived spacing and rate-limit backoff."""
    validate_gh_api_request(endpoint, ctx.args)
    args = _build_api_args(
        endpoint,
        method=method,
        paginate=paginate,
        slurp=slurp,
        jq=jq,
        template=template,
        cache=cache,
        extra_args=ctx.args,
    )

    if dry_run or is_dry_run():
        from devops_cli.roadmap.request_plan import planned_gh

        repeat = MESSAGES.roadmap.plan_repeat_page if paginate else ""
        planned = [planned_gh(args, f"GitHub API {endpoint}", repeat=repeat)]
        render_request_plan(f"Plan for api ({endpoint})", planned)
        return

    from devops_cli.github.api_guard import require_gh_api_argv_access

    require_gh_api_argv_access(args[1:], method_override=method, endpoint_override=endpoint)

    # gh walks every `Link` page of a `--paginate` call in one process, under one timeout.
    timeout = (
        DEFAULT_GH_API_PAGINATE_TIMEOUT_SECONDS
        if paginate
        else DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS
    )
    res = run_gh(args, timeout=timeout)
    if res.returncode != 0:
        from devops_cli.security.sanitizer import mask_secrets

        clean_err = mask_secrets(res.stderr.strip()[:256])
        print_error(f"GitHub API request failed: {clean_err}", safe=True)
        raise typer.Exit(res.returncode)

    if res.stdout:
        from devops_cli.output import write_stream
        from devops_cli.security.sanitizer import mask_secrets

        write_stream(mask_secrets(res.stdout))


# =============================================================================
# Command: devops gh rate-limit
# =============================================================================


@app.command("rate-limit", help=HELP.gh.rate_limit)
@dry_run_class("request-plan")
def rate_limit_cmd(
    output_format: Annotated[
        TableJsonFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = TableJsonFormat.TABLE,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Display GitHub REST and GraphQL API rate limits, quotas, and reset countdowns."""
    if output_format not in {"table", "json"}:
        print_error(f"Unsupported format '{output_format}'. Supported formats: table, json.")
        raise typer.Exit(1)

    if dry_run or is_dry_run():
        from devops_cli.roadmap.request_plan import planned_gh

        planned = [planned_gh(["api", "rate_limit"], "rate_limit")]
        if output_format == "json":
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in planned]}, "json")
            return
        render_request_plan("Plan for rate-limit", planned)
        return

    res = run_gh(["api", "rate_limit"], check=False, quiet=True)
    if res.returncode != 0:
        from devops_cli.security.sanitizer import mask_secrets

        clean_err = mask_secrets(res.stderr.strip()[:256])
        print_error(f"Failed to query rate limits: {clean_err}", safe=True)
        raise typer.Exit(res.returncode)

    try:
        data = parse_rate_limit_payload(res.stdout)
    except GitHubOperationError as exc:
        print_error(str(exc))
        raise typer.Exit(1) from exc

    limiter = get_github_rate_limiter()
    throttles = limiter.get_total_throttles()
    wait_sec = limiter.get_total_wait_seconds()

    if output_format == "json":
        data["total_throttles"] = throttles
        data["total_wait_seconds"] = round(wait_sec, 2)
        from devops_cli.output import write_stream

        write_stream(json.dumps(data, indent=2) + "\n")
        return

    print_table(
        title="GitHub API Rate Limits & Quotas",
        columns=["Resource", "Limit", "Used", "Remaining", "Reset"],
        rows=format_rate_limit_rows(data["resources"]),
    )
    print_info(
        f"Rate Limiter Activity: {throttles} throttle(s), {wait_sec:.1f}s total backoff wait"
    )


@app.command("status", help=HELP.gh.status)
@dry_run_class("request-plan")
def gh_status_cmd(
    org: Annotated[
        str | None, typer.Option("--org", "-o", help="Report status within an organization")
    ] = None,
    exclude: Annotated[
        list[str] | None,
        typer.Option("--exclude", "-e", help="Exclude repositories in owner/name format"),
    ] = None,
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Show status of relevant issues, pull requests, and notifications via gh status."""
    if dry_run or is_dry_run():
        planned = plan_gh_status(
            org=org,
            exclude=exclude,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
        )
        render_request_plan("Plan for gh status", planned)
        return
    _run_gh_passthrough(
        gh_status_args(
            org=org,
            exclude=exclude,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
        )
    )


# =============================================================================
# Command Group: devops gh run
# =============================================================================


@run_app.command("list", help=HELP.gh.run_list)
@dry_run_class("request-plan")
def runs_list_cmd(
    limit: Annotated[
        int | None,
        typer.Option("--limit", "-L", min=1, help="Maximum number of workflow runs to fetch"),
    ] = None,
    branch: Annotated[str | None, typer.Option("--branch", "-b", help="Filter by branch")] = None,
    workflow: Annotated[
        str | None, typer.Option("--workflow", "-w", help="Filter by workflow file or name")
    ] = None,
    status: Annotated[
        str | None, typer.Option("--status", "-s", help="Filter by execution status")
    ] = None,
    json_fields: Annotated[str | None, typer.Option("--json", help=HELP.gh.run_json_fields)] = None,
    jq_expr: Annotated[str | None, typer.Option("--jq", "-q", help=HELP.gh.run_jq_expr)] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List recent GitHub Actions workflow runs via gh run list (#8468)."""
    from devops_cli.github.run_view import runs_list_args, runs_list_requests

    if dry_run or is_dry_run():
        planned = runs_list_requests(
            limit=limit,
            branch=branch,
            workflow=workflow,
            status=status,
            json_fields=json_fields,
            jq_expr=jq_expr,
            repo=repo,
        )
        render_request_plan(
            f"Plan for listing workflow runs ({repo})"
            if repo
            else "Plan for listing workflow runs",
            planned,
        )
        return

    cmd = runs_list_args(
        limit=limit,
        branch=branch,
        workflow=workflow,
        status=status,
        json_fields=json_fields,
        jq_expr=jq_expr,
        repo=repo,
    )
    _run_gh_passthrough(cmd)


@run_app.command("view", help=HELP.gh.run_view)
@dry_run_class("request-plan")
def runs_view_cmd(
    run_id: Annotated[int, typer.Argument(help="Workflow run database ID.")],
    log_failed: Annotated[bool, typer.Option("--log-failed", help=HELP.gh.run_log_failed)] = False,
    full_log: Annotated[bool, typer.Option("--log", help=HELP.gh.run_log)] = False,
    job: Annotated[str | None, typer.Option("--job", "-j", help=HELP.gh.run_job)] = None,
    json_fields: Annotated[str | None, typer.Option("--json", help=HELP.gh.run_json_fields)] = None,
    jq_expr: Annotated[str | None, typer.Option("--jq", "-q", help=HELP.gh.run_jq_expr)] = None,
    attempt: Annotated[
        int | None, typer.Option("--attempt", "-a", min=1, help=HELP.gh.run_attempt)
    ] = None,
    exit_status: Annotated[
        bool, typer.Option("--exit-status", help=HELP.gh.run_exit_status)
    ] = False,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """View details or failure logs of a specific workflow run via gh run view (#8468)."""
    from devops_cli.github.run_view import run_view_args, runs_view_requests

    if dry_run or is_dry_run():
        planned = runs_view_requests(
            run_id,
            log_failed=log_failed,
            full_log=full_log,
            job=job,
            json_fields=json_fields,
            jq_expr=jq_expr,
            attempt=attempt,
            exit_status=exit_status,
            repo=repo,
        )
        render_request_plan(f"Plan for viewing workflow run #{run_id}", planned)
        return

    cmd = run_view_args(
        run_id,
        log_failed=log_failed,
        full_log=full_log,
        job=job,
        json_fields=json_fields,
        jq_expr=jq_expr,
        attempt=attempt,
        exit_status=exit_status,
        repo=repo,
    )
    _run_gh_passthrough(cmd, timeout=DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS)


@run_app.command("download", help=HELP.gh.run_download)
@dry_run_class("request-plan")
def runs_download_cmd(
    run_id: Annotated[int | None, typer.Argument(help=HELP.gh.run_download_id)] = None,
    name: Annotated[
        list[str] | None, typer.Option("--name", "-n", help=HELP.gh.run_download_name)
    ] = None,
    pattern: Annotated[
        list[str] | None, typer.Option("--pattern", "-p", help=HELP.gh.run_download_pattern)
    ] = None,
    dir_path: Annotated[
        str | None, typer.Option("--dir", "-D", help=HELP.gh.run_download_dir)
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Download artifacts generated by a workflow run via gh run download (#8468)."""
    from devops_cli.github.run_view import run_download_args, runs_download_requests

    if dry_run or is_dry_run():
        planned = runs_download_requests(
            run_id,
            name=name or (),
            pattern=pattern or (),
            dir_path=dir_path,
            repo=repo,
        )
        render_request_plan("Plan for downloading workflow run artifacts", planned)
        return

    cmd = run_download_args(
        run_id,
        name=name or (),
        pattern=pattern or (),
        dir_path=dir_path,
        repo=repo,
    )
    _run_gh_passthrough(cmd, timeout=DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS)


# =============================================================================
# GitHub App Token
# =============================================================================


@app.command("app-token", help=HELP.gh.app_token)
@dry_run_class("request-plan")
def app_token_cmd(
    app_name: Annotated[TokenApp, typer.Option("--app", help=HELP.gh.app_token_app)],
    write: Annotated[Path, typer.Option("--write", help=HELP.gh.app_token_write, dir_okay=False)],
    row: Annotated[ServiceRow | None, typer.Option("--row", help=HELP.gh.app_token_row)] = None,
    repo: Annotated[
        str | None,
        typer.Option(
            "--repo", "-R", help=HELP.gh.app_token_repo, callback=owner_repo_option_callback
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Write an installation token of a GitHub App to a file with mode 0600 (#4897, #4573)."""
    from devops_cli.config.constants import CONST_PERM_TOKEN_FILE
    from devops_cli.github.app_token import app_token_plan, write_app_token

    if dry_run or is_dry_run():
        title, planned, notes = app_token_plan(app_name, write, row=row, repo=repo)
        render_request_plan(title, planned, notes)
        return
    written = write_app_token(app_name, write, row=row, repo=repo)
    print_success(
        MESSAGES.gh_app_token.written.format(
            login=written.login,
            path=written.path,
            mode=CONST_PERM_TOKEN_FILE,
            expires_at=written.expires_at.isoformat(),
        ),
        safe=True,
    )


def _run_app_suspension(*, owner: str | None, dry_run: bool, suspend: bool) -> None:
    """Plan or run `app-suspend` / `app-unsuspend` against configured Service App installations."""
    from devops_cli.github.app_suspension import app_suspension_plan, suspend_service_app

    if dry_run or is_dry_run():
        title, planned, notes = app_suspension_plan(owner=owner, suspend=suspend)
        render_request_plan(title, planned, notes)
        return
    texts = MESSAGES.gh_app_suspension
    template = texts.suspended if suspend else texts.unsuspended
    for entry in suspend_service_app(owner=owner, suspend=suspend):
        print_success(
            template.format(
                login=entry.login,
                owner=entry.owner,
                installation_id=entry.installation_id,
            ),
            safe=True,
        )


@app.command("app-suspend", help=HELP.gh.app_suspend)
@dry_run_class("request-plan")
def app_suspend_cmd(
    owner: Annotated[str | None, typer.Option("--owner", help=HELP.gh.app_suspend_owner)] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Suspend configured Service GitHub App installations (#9004)."""
    _run_app_suspension(owner=owner, dry_run=dry_run, suspend=True)


@app.command("app-unsuspend", help=HELP.gh.app_unsuspend)
@dry_run_class("request-plan")
def app_unsuspend_cmd(
    owner: Annotated[str | None, typer.Option("--owner", help=HELP.gh.app_suspend_owner)] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Unsuspend configured Service GitHub App installations (#9004)."""
    _run_app_suspension(owner=owner, dry_run=dry_run, suspend=False)


# =============================================================================
# Secrets Subcommands
# =============================================================================


def _refuse_secret_sync_options(
    environment: str | None, names: list[str], source: str, *, has_file: bool
) -> None:
    """Refuse an empty environment name, and a file with a second source of values (exit 2)."""
    from devops_cli.github.secrets import is_vault_source

    if environment is not None and not environment.strip():
        raise typer.BadParameter(MESSAGES.gh_secret.env_empty, param_hint="'--env'")
    if not has_file:
        return
    if is_vault_source(source):
        raise typer.BadParameter(MESSAGES.gh_secret.from_file_and_vault, param_hint="'--from-file'")
    count = len(set(names))
    if count != 1:
        raise typer.BadParameter(
            MESSAGES.gh_secret.from_file_names.format(count=count), param_hint="'--from-file'"
        )


def _secret_from_input(source: BinaryIO) -> str:
    """The value that `--from-file` gives, or a usage error that quotes no byte of it (exit 2)."""
    from devops_cli.config.secret_input import read_secret_input

    try:
        return read_secret_input(source)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="'--from-file'") from None


def _secret_sync_title(repo: str, environment: str | None, *, plan: bool) -> str:
    """The title of the plan or of the result table of `gh secret sync`."""
    texts = MESSAGES.gh_secret
    if environment is None:
        return (texts.repository_plan if plan else texts.repository_title).format(repo=repo)
    template = texts.environment_plan if plan else texts.environment_title
    return template.format(repo=repo, env=environment)


@secret_app.command("sync", help=HELP.gh.secret_sync)
@dry_run_class("request-plan")
def sync_secrets_cmd(
    secret_names: Annotated[
        str,
        typer.Option("--secret-names", "-n", help=HELP.gh.secret_names),
    ],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    environment: Annotated[
        str | None,
        typer.Option("--env", help=HELP.gh.secret_env),
    ] = None,
    source: Annotated[
        str,
        typer.Option("--source", "-s", help=HELP.gh.secret_source),
    ] = "keyring",
    from_file: Annotated[
        typer.FileBinaryRead | None,
        typer.Option("--from-file", metavar="PATH", help=HELP.gh.secret_from_file),
    ] = None,
    vault_path: Annotated[
        str,
        typer.Option("--vault-path", help=HELP.gh.secret_vault_path),
    ] = "secret/devops",
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Preview secret synchronization without mutations"),
    ] = False,
) -> None:
    """Seal secrets into the repository or one of its environments with libsodium (#6781)."""
    names = [n.strip() for n in secret_names.split(",") if n.strip()]
    _refuse_secret_sync_options(environment, names, source, has_file=from_file is not None)
    target_repo = _resolve_repo(repo)
    if not names:
        print_warning("No secret names provided to synchronize.")
        return

    if dry_run or is_dry_run():
        from devops_cli.github.secrets import sync_secrets_requests

        planned = sync_secrets_requests(target_repo, names, environment)
        render_request_plan(_secret_sync_title(target_repo, environment, plan=True), planned)
        return

    value = None if from_file is None else _secret_from_input(from_file)
    try:
        result = sync_repository_secrets(
            repo=target_repo,
            secret_names=names,
            source=source,
            vault_path=vault_path,
            dry_run=dry_run,
            environment=environment,
            value=value,
        )
    except Exception as exc:
        print_error(f"Secret synchronization failed: {exc}")
        raise typer.Exit(1) from exc

    columns = ["Secret Name", "Source", "Status", "Details"]
    rows = [[it.name, it.source, it.status.upper(), it.message] for it in result.items]
    mode_text = "[status.warn][DRY RUN][/status.warn] " if result.dry_run else ""
    title = _secret_sync_title(target_repo, environment, plan=False)
    print_table(f"{mode_text}{title}", columns, rows)

    summary = (
        f"{mode_text}Synced: {len(result.synced_secrets)}, "
        f"Missing in source: {len(result.missing_secrets)}, "
        f"Failed: {len(result.failed_secrets)}"
    )
    if result.failed_secrets or result.missing_secrets:
        print_warning(summary)
        if result.failed_secrets:
            raise typer.Exit(1)
    else:
        print_success(summary)


@secret_app.command("list", help=HELP.gh.secret_list)
@dry_run_class("request-plan")
def list_secrets_cmd(
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    environment: Annotated[
        str | None, typer.Option("--env", "-e", help="List secrets for an environment")
    ] = None,
    org: Annotated[
        str | None, typer.Option("--org", "-o", help="List secrets for an organization")
    ] = None,
    app: Annotated[
        str | None,
        typer.Option(
            "--app",
            "-a",
            help="List secrets for an application: actions, agents, codespaces, dependabot",
        ),
    ] = None,
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List secrets configured in a repository, environment, or organization via gh secret list."""
    if dry_run or is_dry_run():
        planned = plan_secret_list(
            repo=repo,
            environment=environment,
            org=org,
            app=app,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
        )
        render_request_plan("Plan for gh secret list", planned)
        return
    _run_gh_passthrough(
        secret_list_args(
            repo=repo,
            environment=environment,
            org=org,
            app=app,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
        )
    )


# =============================================================================
# Project Metrics Subcommand
# =============================================================================


def _render_releases_table(releases: list[ReleaseCadenceMetric], repo: str) -> None:
    """Render release frequency, cadence, and volume table."""
    columns = ["Release", "Published Date", "Cadence", "Commits", "Merged PRs"]
    rows = [
        [
            r.tag,
            r.published_at,
            f"{r.days_since_prev:g}d" if r.days_since_prev > 0 else "—",
            str(r.commit_count),
            str(r.pr_count),
        ]
        for r in releases
    ]
    print_table(f"Release Cadence & Velocity ({repo})", columns, rows)


def _render_workflows_table(workflows: list[WorkflowRunMetric], repo: str) -> None:
    """Render CI workflow checks and pass rates table."""
    columns = ["Workflow", "Total Runs", "Passed", "Failed", "Other", "Pass Rate"]
    rows = [
        [
            w.workflow,
            str(w.total_runs),
            str(w.passed),
            str(w.failed),
            str(w.other),
            f"{w.pass_rate:.1f}%",
        ]
        for w in workflows
    ]
    print_table(f"CI Quality Gates & Checks Pass Rates ({repo})", columns, rows)


def _render_milestones_table(milestones: list[MilestoneMetric], repo: str) -> None:
    """Render milestone item progress table."""
    columns = ["Milestone", "State", "Open", "Closed", "Total", "Completion"]
    rows = [
        [
            m.milestone,
            m.state.upper(),
            str(m.open_items),
            str(m.closed_items),
            str(m.total_items),
            f"{m.completion_rate:.1f}%",
        ]
        for m in milestones
    ]
    print_table(f"Milestone Progress ({repo})", columns, rows)


def _render_labels_table(labels: list[LabelTaxonomyMetric], repo: str) -> None:
    """Render open issues breakdown by taxonomy label."""
    columns = ["Category", "Taxonomy Label", "Open Items"]
    rows = [[lbl.category, lbl.label, str(lbl.count)] for lbl in labels[:15]]
    print_table(f"Taxonomy Labels Breakdown ({repo})", columns, rows)


def _traffic_summary_line(traffic: TrafficSummaryMetric) -> str:
    """The 14-day traffic line of the summary panel, or the note that none was collected."""
    if not traffic.traffic_collected:
        return "14-Day Traffic: [bold]not collected[/bold]"
    return (
        f"14-Day Traffic: [bold]{traffic.views_count}[/bold] views ({traffic.views_uniques} unique) | "
        f"[bold]{traffic.clones_count}[/bold] clones ({traffic.clones_uniques} unique)"
    )


def _render_traffic_tables(traffic: TrafficSummaryMetric, repo: str) -> None:
    """Render top referral sources and popular paths traffic tables."""
    if traffic.referrers:
        columns = ["Referrer Source", "Views", "Unique Visitors"]
        rows = [[r.referrer, str(r.count), str(r.uniques)] for r in traffic.referrers[:10]]
        print_table(f"Top Referral Sources - 14 Days ({repo})", columns, rows)
    if traffic.paths:
        columns = ["Path", "Title", "Views", "Unique Visitors"]
        rows = [[p.path, p.title[:40], str(p.count), str(p.uniques)] for p in traffic.paths[:10]]
        print_table(f"Popular Content Paths - 14 Days ({repo})", columns, rows)


def _handle_metrics_dry_run(
    target_repo: str, ci_limit: int, output_format: str, json_output: bool
) -> None:
    from devops_cli.github.metrics import project_metrics_requests

    planned = project_metrics_requests(target_repo, ci_limit=ci_limit)
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in planned]}, resolved)
        return
    render_request_plan(f"Plan for project metrics ({target_repo})", planned)


def _refuse_filtered_snapshot(emit_telemetry: bool, limit: int, milestone: str | None) -> None:
    """Refuse a snapshot for telemetry that a filter cuts: the project series reads as the whole
    repository, and a filtered snapshot stays in the time range of the dashboard (#4690)."""
    if not emit_telemetry:
        return
    if milestone is not None:
        raise ValidationError(
            MESSAGES.gh_metrics.telemetry_filtered.format(option="--milestone"), field="milestone"
        )
    if limit != DEFAULT_PROJECT_METRICS_RELEASE_LIMIT:
        raise ValidationError(
            MESSAGES.gh_metrics.telemetry_filtered.format(option="--limit"), field="limit"
        )


@app.command("metrics")
@dry_run_class("request-plan")
def project_metrics_cmd(
    limit: Annotated[
        int,
        typer.Option("--limit", help="Number of recent releases to inspect"),
    ] = DEFAULT_PROJECT_METRICS_RELEASE_LIMIT,
    ci_limit: Annotated[
        int,
        typer.Option("--ci-limit", help="Number of recent CI workflow runs to inspect"),
    ] = 50,
    milestone: Annotated[
        str | None,
        typer.Option("--milestone", "-m", help="Filter metrics to a specific milestone"),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit structured JSON metrics report"),
    ] = False,
    emit_telemetry: Annotated[
        bool,
        typer.Option(
            "--emit-telemetry",
            help="Emit project and velocity metrics over OpenTelemetry to Prometheus",
        ),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Display comprehensive project metrics including release frequency, PRs, commits, CI pass rates, milestones, and roadmap Items."""
    _refuse_filtered_snapshot(emit_telemetry, limit, milestone)
    target_repo = _resolve_repo(repo)
    if dry_run or is_dry_run():
        _handle_metrics_dry_run(target_repo, ci_limit, output_format, json_output)
        return

    report = collect_project_metrics_report(
        repo=target_repo,
        release_limit=limit,
        ci_limit=ci_limit,
        milestone_filter=milestone,
    )

    if emit_telemetry:
        emit_project_metrics_telemetry(report)

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(), resolved)
        return

    summary_text = (
        f"Repository: [bold]{report.repo}[/bold]\n"
        f"Generated: [accent]{report.generated_at}[/accent]\n"
        f"Total Releases Tracked: [bold]{report.total_releases}[/bold]\n"
        f"Average Release Cadence: [bold]{report.average_cadence_days} days[/bold]\n"
        f"GitHub Stars: [bold]{report.traffic.stars}[/bold] | Forks: [bold]{report.traffic.forks}[/bold] | Open Issues: [bold]{report.traffic.open_issues}[/bold]\n"
        f"{_traffic_summary_line(report.traffic)}"
    )
    print_panel(summary_text, title="Engineering Velocity & Project Metrics")

    if report.releases:
        _render_releases_table(report.releases, target_repo)
    if report.workflow_runs:
        _render_workflows_table(report.workflow_runs, target_repo)
    if report.milestones:
        _render_milestones_table(report.milestones, target_repo)
    if report.taxonomy_labels:
        _render_labels_table(report.taxonomy_labels, target_repo)
    if report.traffic.referrers or report.traffic.paths:
        _render_traffic_tables(report.traffic, target_repo)

    if emit_telemetry:
        print_success("Emitted project velocity metrics over OpenTelemetry to Prometheus.")


# =============================================================================
# Repo, Ruleset, Variable, and Org Pass-Through Subcommands (#5323)
# =============================================================================


@repo_app.command("view", help=HELP.gh.repo_view)
@dry_run_class("request-plan")
def repo_view_cmd(
    repository: Annotated[
        str | None, typer.Argument(help="Repository in OWNER/REPO or URL format.")
    ] = None,
    branch: Annotated[
        str | None, typer.Option("--branch", "-b", help="View a specific branch.")
    ] = None,
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """View repository details and README via gh repo view."""
    _dispatch_gh_passthrough(
        "gh repo view",
        title="Plan for gh repo view",
        target=f"repos/{repository or ':owner/:repo'}",
        dry_run=dry_run,
        build_argv=lambda: repo_view_args(
            repository,
            branch=branch,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
        ),
    )


@repo_app.command("list", help=HELP.gh.repo_list)
@dry_run_class("request-plan")
def repo_list_cmd(
    owner: Annotated[str | None, typer.Argument(help="Owner or organization login.")] = None,
    archived: Annotated[
        bool, typer.Option("--archived", help="Show only archived repositories.")
    ] = False,
    no_archived: Annotated[
        bool, typer.Option("--no-archived", help="Omit archived repositories.")
    ] = False,
    fork: Annotated[bool, typer.Option("--fork", help="Show only forks.")] = False,
    source: Annotated[bool, typer.Option("--source", help="Show only non-forks.")] = False,
    language: Annotated[
        str | None, typer.Option("--language", "-l", help="Filter by primary coding language.")
    ] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", "-L", min=1, help="Maximum number of repositories.")
    ] = None,
    topic: Annotated[
        list[str] | None, typer.Option("--topic", help="Filter by topic (repeatable).")
    ] = None,
    visibility: Annotated[
        str | None,
        typer.Option("--visibility", help="Filter by visibility: public, private, or internal."),
    ] = None,
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """List repositories for an owner or organization via gh repo list."""
    _dispatch_gh_passthrough(
        "gh repo list",
        title="Plan for gh repo list",
        target=f"users/{owner}/repos" if owner else "user/repos",
        dry_run=dry_run,
        build_argv=lambda: repo_list_args(
            owner,
            archived=archived,
            no_archived=no_archived,
            fork=fork,
            source=source,
            language=language,
            limit=limit,
            topic=topic,
            visibility=visibility,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
        ),
    )


@repo_app.command("edit", help=HELP.gh.repo_edit)
@dry_run_class("request-plan")
def repo_edit_cmd(
    repository: Annotated[
        str | None, typer.Argument(help="Repository in OWNER/REPO or URL format.")
    ] = None,
    description: Annotated[
        str | None, typer.Option("--description", "-d", help="Description of the repository.")
    ] = None,
    homepage: Annotated[
        str | None, typer.Option("--homepage", help="Repository home page URL.")
    ] = None,
    default_branch: Annotated[
        str | None, typer.Option("--default-branch", help="Set the default branch name.")
    ] = None,
    visibility: Annotated[
        str | None,
        typer.Option("--visibility", help="Change visibility to public, private, or internal."),
    ] = None,
    accept_visibility_change_consequences: Annotated[
        bool,
        typer.Option(
            "--accept-visibility-change-consequences",
            help="Accept consequences of changing repository visibility.",
        ),
    ] = False,
    add_topic: Annotated[
        list[str] | None, typer.Option("--add-topic", help="Add repository topic (repeatable).")
    ] = None,
    remove_topic: Annotated[
        list[str] | None,
        typer.Option("--remove-topic", help="Remove repository topic (repeatable)."),
    ] = None,
    allow_forking: Annotated[
        bool | None, typer.Option("--allow-forking/--no-allow-forking", help="Allow forking.")
    ] = None,
    allow_update_branch: Annotated[
        bool | None,
        typer.Option("--allow-update-branch/--no-allow-update-branch", help="Allow branch update."),
    ] = None,
    delete_branch_on_merge: Annotated[
        bool | None,
        typer.Option(
            "--delete-branch-on-merge/--no-delete-branch-on-merge",
            help="Delete head branches after merge.",
        ),
    ] = None,
    enable_advanced_security: Annotated[
        bool | None,
        typer.Option(
            "--enable-advanced-security/--no-enable-advanced-security",
            help="Toggle GitHub Advanced Security.",
        ),
    ] = None,
    enable_auto_merge: Annotated[
        bool | None,
        typer.Option("--enable-auto-merge/--no-enable-auto-merge", help="Toggle auto-merge."),
    ] = None,
    enable_discussions: Annotated[
        bool | None,
        typer.Option("--enable-discussions/--no-enable-discussions", help="Toggle discussions."),
    ] = None,
    enable_issues: Annotated[
        bool | None, typer.Option("--enable-issues/--no-enable-issues", help="Toggle issues.")
    ] = None,
    enable_merge_commit: Annotated[
        bool | None,
        typer.Option(
            "--enable-merge-commit/--no-enable-merge-commit", help="Toggle merge commits."
        ),
    ] = None,
    enable_projects: Annotated[
        bool | None,
        typer.Option("--enable-projects/--no-enable-projects", help="Toggle projects."),
    ] = None,
    enable_rebase_merge: Annotated[
        bool | None,
        typer.Option(
            "--enable-rebase-merge/--no-enable-rebase-merge", help="Toggle rebase merges."
        ),
    ] = None,
    enable_secret_scanning: Annotated[
        bool | None,
        typer.Option(
            "--enable-secret-scanning/--no-enable-secret-scanning",
            help="Toggle secret scanning.",
        ),
    ] = None,
    enable_secret_scanning_push_protection: Annotated[
        bool | None,
        typer.Option(
            "--enable-secret-scanning-push-protection/--no-enable-secret-scanning-push-protection",
            help="Toggle secret scanning push protection.",
        ),
    ] = None,
    enable_squash_merge: Annotated[
        bool | None,
        typer.Option(
            "--enable-squash-merge/--no-enable-squash-merge", help="Toggle squash merges."
        ),
    ] = None,
    enable_wiki: Annotated[
        bool | None, typer.Option("--enable-wiki/--no-enable-wiki", help="Toggle wiki.")
    ] = None,
    squash_merge_commit_message: Annotated[
        str | None,
        typer.Option("--squash-merge-commit-message", help="Default squash merge commit message."),
    ] = None,
    template: Annotated[
        bool | None,
        typer.Option("--template/--no-template", help="Mark repository as a template repository."),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Edit repository settings via gh repo edit."""
    _dispatch_gh_passthrough(
        "gh repo edit",
        title="Plan for gh repo edit",
        target=f"repos/{repository or ':owner/:repo'}",
        dry_run=dry_run,
        build_argv=lambda: repo_edit_args(
            repository,
            description=description,
            homepage=homepage,
            default_branch=default_branch,
            visibility=visibility,
            accept_visibility_change_consequences=accept_visibility_change_consequences,
            add_topic=add_topic,
            remove_topic=remove_topic,
            allow_forking=allow_forking,
            allow_update_branch=allow_update_branch,
            delete_branch_on_merge=delete_branch_on_merge,
            enable_advanced_security=enable_advanced_security,
            enable_auto_merge=enable_auto_merge,
            enable_discussions=enable_discussions,
            enable_issues=enable_issues,
            enable_merge_commit=enable_merge_commit,
            enable_projects=enable_projects,
            enable_rebase_merge=enable_rebase_merge,
            enable_secret_scanning=enable_secret_scanning,
            enable_secret_scanning_push_protection=enable_secret_scanning_push_protection,
            enable_squash_merge=enable_squash_merge,
            enable_wiki=enable_wiki,
            squash_merge_commit_message=squash_merge_commit_message,
            template=template,
        ),
    )


@repo_app.command("archive", help=HELP.gh.repo_archive)
@dry_run_class("request-plan")
def repo_archive_cmd(
    repository: Annotated[
        str | None, typer.Argument(help="Repository in OWNER/REPO or URL format.")
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip confirmation prompt.")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Archive a GitHub repository via gh repo archive."""
    _dispatch_gh_passthrough(
        "gh repo archive",
        title="Plan for gh repo archive",
        target=f"repos/{repository or ':owner/:repo'}",
        dry_run=dry_run,
        build_argv=lambda: repo_archive_args(repository, yes=yes, unarchive=False),
    )


@repo_app.command("unarchive", help=HELP.gh.repo_unarchive)
@dry_run_class("request-plan")
def repo_unarchive_cmd(
    repository: Annotated[
        str | None, typer.Argument(help="Repository in OWNER/REPO or URL format.")
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip confirmation prompt.")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Unarchive a GitHub repository via gh repo unarchive."""
    _dispatch_gh_passthrough(
        "gh repo unarchive",
        title="Plan for gh repo unarchive",
        target=f"repos/{repository or ':owner/:repo'}",
        dry_run=dry_run,
        build_argv=lambda: repo_archive_args(repository, yes=yes, unarchive=True),
    )


@repo_app.command("rename", help=HELP.gh.repo_rename)
@dry_run_class("request-plan")
def repo_rename_cmd(
    new_name: Annotated[str | None, typer.Argument(help="New repository name.")] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip confirmation prompt.")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Rename a GitHub repository via gh repo rename."""
    _dispatch_gh_passthrough(
        "gh repo rename",
        title="Plan for gh repo rename",
        target=f"repos/{repo or ':owner/:repo'}",
        dry_run=dry_run,
        build_argv=lambda: repo_rename_args(new_name, repo=repo, yes=yes),
    )


@repo_autolink_app.command("list", help=HELP.gh.repo_autolink_list)
@dry_run_class("request-plan")
def repo_autolink_list_cmd(
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """List autolink references for a repository via gh repo autolink list."""
    _dispatch_gh_passthrough(
        "gh repo autolink list",
        title="Plan for gh repo autolink list",
        target=f"repos/{repo or ':owner/:repo'}/autolinks",
        dry_run=dry_run,
        build_argv=lambda: repo_autolink_list_args(
            repo=repo, json_fields=json_fields, jq_expr=jq_expr, template=template
        ),
    )


@repo_autolink_app.command("view", help=HELP.gh.repo_autolink_view)
@dry_run_class("request-plan")
def repo_autolink_view_cmd(
    autolink_id: Annotated[str, typer.Argument(help="Autolink ID.")],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """View an autolink reference via gh repo autolink view."""
    _dispatch_gh_passthrough(
        "gh repo autolink view",
        title="Plan for gh repo autolink view",
        target=f"repos/{repo or ':owner/:repo'}/autolinks/{autolink_id}",
        dry_run=dry_run,
        build_argv=lambda: repo_autolink_view_args(
            autolink_id, repo=repo, json_fields=json_fields, jq_expr=jq_expr, template=template
        ),
    )


@repo_autolink_app.command("create", help=HELP.gh.repo_autolink_create)
@dry_run_class("request-plan")
def repo_autolink_create_cmd(
    key_prefix: Annotated[str, typer.Argument(help="Autolink key prefix.")],
    url_template: Annotated[str, typer.Argument(help="Autolink target URL template.")],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    numeric: Annotated[
        bool, typer.Option("--numeric", "-n", help="Mark autolink as numeric.")
    ] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Create a repository autolink reference via gh repo autolink create."""
    _dispatch_gh_passthrough(
        "gh repo autolink create",
        title="Plan for gh repo autolink create",
        target=f"repos/{repo or ':owner/:repo'}/autolinks",
        dry_run=dry_run,
        build_argv=lambda: repo_autolink_create_args(
            key_prefix, url_template, repo=repo, numeric=numeric
        ),
    )


@repo_autolink_app.command("delete", help=HELP.gh.repo_autolink_delete)
@dry_run_class("request-plan")
def repo_autolink_delete_cmd(
    autolink_id: Annotated[str, typer.Argument(help="Autolink ID.")],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Confirm deletion without prompting.")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Delete a repository autolink reference via gh repo autolink delete."""
    _dispatch_gh_passthrough(
        "gh repo autolink delete",
        title="Plan for gh repo autolink delete",
        target=f"repos/{repo or ':owner/:repo'}/autolinks/{autolink_id}",
        dry_run=dry_run,
        build_argv=lambda: repo_autolink_delete_args(autolink_id, repo=repo, yes=yes),
    )


@repo_deploy_key_app.command("list", help=HELP.gh.repo_deploy_key_list)
@dry_run_class("request-plan")
def repo_deploy_key_list_cmd(
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """List deploy keys in a repository via gh repo deploy-key list."""
    _dispatch_gh_passthrough(
        "gh repo deploy-key list",
        title="Plan for gh repo deploy-key list",
        target=f"repos/{repo or ':owner/:repo'}/keys",
        dry_run=dry_run,
        build_argv=lambda: repo_deploy_key_list_args(
            repo=repo, json_fields=json_fields, jq_expr=jq_expr, template=template
        ),
    )


@repo_deploy_key_app.command("add", help=HELP.gh.repo_deploy_key_add)
@dry_run_class("request-plan")
def repo_deploy_key_add_cmd(
    key_file: Annotated[str, typer.Argument(help="Path to public key file.")],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    allow_write: Annotated[
        bool, typer.Option("--allow-write", "-w", help="Allow write access for the key.")
    ] = False,
    title: Annotated[
        str | None, typer.Option("--title", "-t", help="Title of the new key.")
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Add a deploy key to a repository via gh repo deploy-key add."""
    _dispatch_gh_passthrough(
        "gh repo deploy-key add",
        title="Plan for gh repo deploy-key add",
        target=f"repos/{repo or ':owner/:repo'}/keys",
        dry_run=dry_run,
        build_argv=lambda: repo_deploy_key_add_args(
            key_file, repo=repo, allow_write=allow_write, title=title
        ),
    )


@repo_deploy_key_app.command("delete", help=HELP.gh.repo_deploy_key_delete)
@dry_run_class("request-plan")
def repo_deploy_key_delete_cmd(
    key_id: Annotated[str, typer.Argument(help="Deploy key ID.")],
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Delete a deploy key from a repository via gh repo deploy-key delete."""
    _dispatch_gh_passthrough(
        "gh repo deploy-key delete",
        title="Plan for gh repo deploy-key delete",
        target=f"repos/{repo or ':owner/:repo'}/keys/{key_id}",
        dry_run=dry_run,
        build_argv=lambda: repo_deploy_key_delete_args(key_id, repo=repo),
    )


@ruleset_app.command("list", help=HELP.gh.ruleset_list)
@dry_run_class("request-plan")
def ruleset_list_cmd(
    limit: Annotated[
        int | None, typer.Option("--limit", "-L", min=1, help="Maximum number of rulesets to list.")
    ] = None,
    org: Annotated[
        str | None, typer.Option("--org", "-o", help="List organization-wide rulesets.")
    ] = None,
    parents: Annotated[
        bool | None,
        typer.Option("--parents/--no-parents", "-p", help="Include higher-level rulesets."),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """List repository or organization rulesets via gh ruleset list."""
    target = f"orgs/{org}/rulesets" if org else f"repos/{repo or ':owner/:repo'}/rulesets"
    _dispatch_gh_passthrough(
        "gh ruleset list",
        title="Plan for gh ruleset list",
        target=target,
        dry_run=dry_run,
        build_argv=lambda: ruleset_list_args(limit=limit, org=org, parents=parents, repo=repo),
    )


@ruleset_app.command("view", help=HELP.gh.ruleset_view)
@dry_run_class("request-plan")
def ruleset_view_cmd(
    ruleset_id: Annotated[str | None, typer.Argument(help="Ruleset ID.")] = None,
    org: Annotated[
        str | None, typer.Option("--org", "-o", help="Organization name for org-level ruleset.")
    ] = None,
    parents: Annotated[
        bool | None,
        typer.Option("--parents/--no-parents", "-p", help="Include higher-level rulesets."),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """View details of a ruleset via gh ruleset view."""
    suffix = f"/{ruleset_id}" if ruleset_id else ""
    target = (
        f"orgs/{org}/rulesets{suffix}"
        if org
        else f"repos/{repo or ':owner/:repo'}/rulesets{suffix}"
    )
    _dispatch_gh_passthrough(
        "gh ruleset view",
        title="Plan for gh ruleset view",
        target=target,
        dry_run=dry_run,
        build_argv=lambda: ruleset_view_args(ruleset_id, org=org, parents=parents, repo=repo),
    )


@ruleset_app.command("check", help=HELP.gh.ruleset_check)
@dry_run_class("request-plan")
def ruleset_check_cmd(
    branch: Annotated[str | None, typer.Argument(help="Branch name to check.")] = None,
    default: Annotated[
        bool, typer.Option("--default", help="Check rules on default branch.")
    ] = False,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """View rulesets that apply to a branch via gh ruleset check."""
    _dispatch_gh_passthrough(
        "gh ruleset check",
        title="Plan for gh ruleset check",
        target=f"repos/{repo or ':owner/:repo'}/rules/branches/{branch or 'HEAD'}",
        dry_run=dry_run,
        build_argv=lambda: ruleset_check_args(branch, default=default, repo=repo),
    )


@variable_app.command("list", help=HELP.gh.variable_list)
@dry_run_class("request-plan")
def variable_list_cmd(
    env: Annotated[
        str | None, typer.Option("--env", "-e", help="List variables for an environment.")
    ] = None,
    org: Annotated[
        str | None, typer.Option("--org", "-o", help="List variables for an organization.")
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """List repository, environment, or organization variables via gh variable list."""
    target = (
        f"orgs/{org}/actions/variables"
        if org
        else f"repos/{repo or ':owner/:repo'}/actions/variables"
    )
    _dispatch_gh_passthrough(
        "gh variable list",
        title="Plan for gh variable list",
        target=target,
        dry_run=dry_run,
        build_argv=lambda: variable_list_args(
            env=env,
            org=org,
            repo=repo,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
        ),
    )


@variable_app.command("get", help=HELP.gh.variable_get)
@dry_run_class("request-plan")
def variable_get_cmd(
    name: Annotated[str, typer.Argument(help="Variable name.")],
    env: Annotated[
        str | None, typer.Option("--env", "-e", help="Get a variable for an environment.")
    ] = None,
    org: Annotated[
        str | None, typer.Option("--org", "-o", help="Get a variable for an organization.")
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    json_fields: Annotated[
        str | None, typer.Option("--json", help="Output JSON with the specified fields")
    ] = None,
    jq_expr: Annotated[
        str | None, typer.Option("--jq", "-q", help="Filter JSON output using a jq expression")
    ] = None,
    template: Annotated[
        str | None, typer.Option("--template", "-t", help="Format JSON output using a Go template")
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Get a repository, environment, or organization variable via gh variable get."""
    target = (
        f"orgs/{org}/actions/variables/{name}"
        if org
        else f"repos/{repo or ':owner/:repo'}/actions/variables/{name}"
    )
    _dispatch_gh_passthrough(
        "gh variable get",
        title="Plan for gh variable get",
        target=target,
        dry_run=dry_run,
        build_argv=lambda: variable_get_args(
            name,
            env=env,
            org=org,
            repo=repo,
            json_fields=json_fields,
            jq_expr=jq_expr,
            template=template,
        ),
    )


@variable_app.command("set", help=HELP.gh.variable_set)
@dry_run_class("request-plan")
def variable_set_cmd(
    name: Annotated[str, typer.Argument(help="Variable name.")],
    body: Annotated[str | None, typer.Option("--body", "-b", help="Variable value.")] = None,
    env: Annotated[
        str | None, typer.Option("--env", "-e", help="Set deployment environment variable.")
    ] = None,
    env_file: Annotated[
        str | None, typer.Option("--env-file", "-f", help="Load variables from a dotenv file.")
    ] = None,
    org: Annotated[
        str | None, typer.Option("--org", "-o", help="Set organization variable.")
    ] = None,
    repos: Annotated[
        list[str] | None,
        typer.Option("--repos", "-r", help="Repositories with access to an organization variable."),
    ] = None,
    visibility: Annotated[
        str | None,
        typer.Option(
            "--visibility", "-v", help="Organization variable visibility: all, private, selected."
        ),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Set a repository, environment, or organization variable via gh variable set."""
    target = (
        f"orgs/{org}/actions/variables/{name}"
        if org
        else f"repos/{repo or ':owner/:repo'}/actions/variables/{name}"
    )
    _dispatch_gh_passthrough(
        "gh variable set",
        title="Plan for gh variable set",
        target=target,
        dry_run=dry_run,
        build_argv=lambda: variable_set_args(
            name,
            body=body,
            env=env,
            env_file=env_file,
            org=org,
            repos=repos,
            visibility=visibility,
            repo=repo,
        ),
    )


@variable_app.command("delete", help=HELP.gh.variable_delete)
@dry_run_class("request-plan")
def variable_delete_cmd(
    name: Annotated[str, typer.Argument(help="Variable name.")],
    env: Annotated[
        str | None, typer.Option("--env", "-e", help="Delete variable from an environment.")
    ] = None,
    org: Annotated[
        str | None, typer.Option("--org", "-o", help="Delete variable from an organization.")
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help="Target repository", callback=owner_repo_option_callback),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Delete a repository, environment, or organization variable via gh variable delete."""
    target = (
        f"orgs/{org}/actions/variables/{name}"
        if org
        else f"repos/{repo or ':owner/:repo'}/actions/variables/{name}"
    )
    _dispatch_gh_passthrough(
        "gh variable delete",
        title="Plan for gh variable delete",
        target=target,
        dry_run=dry_run,
        build_argv=lambda: variable_delete_args(name, env=env, org=org, repo=repo),
    )


@org_app.command("list", help=HELP.gh.org_list)
@dry_run_class("request-plan")
def org_list_cmd(
    limit: Annotated[
        int | None, typer.Option("--limit", "-L", min=1, help="Maximum number of organizations.")
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """List organizations for the authenticated user via gh org list."""
    _dispatch_gh_passthrough(
        "gh org list",
        title="Plan for gh org list",
        target="user/orgs",
        dry_run=dry_run,
        build_argv=lambda: org_list_args(limit=limit),
    )
