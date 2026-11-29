"""GitHub Views, Projects, Milestones, and Labels management command group."""

from __future__ import annotations

import datetime
import json
import logging
import urllib.parse
from collections.abc import Iterator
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
    DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
    DEFAULT_PROJECT_METRICS_RELEASE_LIMIT,
)
from devops_cli.core.cli import new_typer
from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.app_token import TokenApp
from devops_cli.github.branch_protection import (
    audit_branch_protection,
    load_branch_protection_policies,
    sync_branch_protection,
)
from devops_cli.github.client import GhCliClient
from devops_cli.github.issues import (
    audit_issues_triage,
    get_issues_summary,
    issue_close_args,
    issue_create_args,
    issue_edit_args,
    issue_list_args,
    issue_reopen_args,
    issue_status_args,
    issue_view_args,
    plan_issue_close,
    plan_issue_create,
    plan_issue_edit,
    plan_issue_list,
    plan_issue_reopen,
    plan_issue_status,
    plan_issue_view,
)
from devops_cli.github.labels import (
    audit_repository_labels,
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
    ReconcileResult,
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
    sync_remote_project,
    sync_remote_project_views,
    sync_views_requests,
)
from devops_cli.github.rate_limit_view import (
    format_rate_limit_rows,
    parse_rate_limit_payload,
)
from devops_cli.github.rate_limiter import get_github_rate_limiter, run_gh
from devops_cli.github.secrets import (
    list_repository_secrets,
    sync_repository_secrets,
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
branch_protection_app = new_typer(help=HELP.gh.branch_protection_app, no_args_is_help=True)
secret_app = new_typer(help=HELP.gh.secret_app, no_args_is_help=True)

app.add_typer(label_app, name="label")
app.add_typer(milestones_app, name="milestones")
app.add_typer(project_app, name="project")
app.add_typer(views_app, name="views")
app.add_typer(pages_app, name="pages")
app.add_typer(issue_app, name="issue")
app.add_typer(run_app, name="run")
app.add_typer(branch_protection_app, name="branch-protection", help=HELP.gh.branch_protection_app)
app.add_typer(secret_app, name="secret", help=HELP.gh.secret_app)
app.add_typer(pr_app, name="pr")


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
    res = run_gh(cmd, check=False, quiet=True, use_cache=True, cache_ttl=30.0)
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
    res = run_gh(cmd, check=False, quiet=True, use_cache=True, cache_ttl=15.0)
    if res.returncode == 0 and res.stdout.strip():
        try:
            return json.loads(res.stdout)  # type: ignore[no-any-return]
        except json.JSONDecodeError:
            pass
    return []


# =============================================================================
# Labels Subcommands
# =============================================================================


@label_app.command("list")
@dry_run_class("request-plan")
def list_labels(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List all labels defined in the remote repository."""
    target_repo = _resolve_repo(repo)
    if dry_run or is_dry_run():
        planned = labels_list_requests(target_repo)
        render_request_plan(f"Plan for listing labels in {target_repo}", planned)
        return
    labels = _get_repo_labels(repo)
    if not labels:
        print_info("No remote repository labels found or gh CLI not configured.")
        return

    columns = ["Label Name", "Color", "Description"]
    rows = [
        [
            f"#{lbl.get('color', '')} {lbl.get('name', '')}",
            lbl.get("color", ""),
            lbl.get("description", "") or "—",
        ]
        for lbl in labels
    ]
    print_table("Repository Labels", columns, rows)


@label_app.command("sync")
@dry_run_class("request-plan")
def sync_labels(
    file: Annotated[
        Path,
        typer.Option("--file", "-f", help="Path to declarative labels.yml file"),
    ] = Path(".github/labels.yml"),
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
    mode_text = "[yellow][DRY RUN][/yellow] " if result.dry_run else ""
    print_success(
        f"{mode_text}Label sync complete for {target_repo}: "
        f"{result.created_count} to create, {result.updated_count} to update, "
        f"{result.deleted_count} deleted, {result.unchanged_count} unchanged "
        f"(before: {result.before_count}, after: {result.after_count})."
    )


@label_app.command("audit")
@dry_run_class("request-plan")
def audit_labels(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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


@project_app.command("sync", help=HELP.gh.project_sync)
@dry_run_class("request-plan")
def sync_project(
    template_file: Annotated[
        Path | None,
        typer.Option("--template", "-t", help=HELP.gh.project_template_file),
    ] = None,
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run/--no-dry-run", help=HELP.gh.project_sync_dry_run),
    ] = False,
    reconcile_fields: Annotated[
        bool,
        typer.Option(
            "--reconcile-fields/--no-reconcile-fields",
            help=HELP.gh.reconcile_fields,
        ),
    ] = True,
) -> None:
    """Find or create the template's board, link it, create its missing fields and reconcile Status and Priority on its cards."""
    target_repo = repo or _resolve_repo()
    owner = target_repo.split("/")[0] if "/" in target_repo else "@me"
    template = load_project_template(template_file)
    res = sync_remote_project(
        owner=owner,
        repo=target_repo,
        template=template,
        dry_run=dry_run or is_dry_run(),
        reconcile_fields=reconcile_fields,
    )
    texts = MESSAGES.project
    if res.dry_run:
        heading = "\n\n".join(
            [
                f"devops gh project sync for {target_repo}",
                f"[DRY RUN] No request was made. {MESSAGES.roadmap.plan_dry_run}",
            ]
        )
        render_request_plan(heading, res.requests, texts.dry_run_notes, described=True)
        return
    print_success(
        texts.sync_done.format(
            title=res.project_title,
            number=res.project_number,
            linked=texts.sync_linked.format(repo=target_repo) if res.linked else "",
            fields=", ".join(res.fields_provisioned) or texts.sync_fields_current,
        )
    )
    if res.reconcile is not None:
        _report_reconcile(res.reconcile, target_repo)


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


def _report_reconcile(result: ReconcileResult, repo: str) -> None:
    """Print a reconcile run: its request plan, or its changes, summary and stop; exit 1 when
    it stopped before making every planned change."""
    texts = MESSAGES.project
    if result.mode == "dry-run":
        heading = "\n\n".join(
            [texts.dry_run_title.format(repo=repo), MESSAGES.roadmap.plan_dry_run]
        )
        render_request_plan(heading, result.requests, texts.dry_run_notes, described=True)
        return
    if result.shown:
        # Board options and label names are remote text, printed as written.
        print(
            texts.changes_title.format(number=result.project_number),
            columns=["Item", "Field", "Old", "New", "Source"],
            rows=[[c.item, c.field, c.old or "(unset)", c.new, c.source] for c in result.shown],
            safe=True,
        )
    stop = result.stop_line()
    if stop is None:
        print_success(result.summary())
        return
    # A failed write's stop line carries gh's error, which is remote text.
    print_error(stop, safe=True)
    raise typer.Exit(1)


@project_app.command("reconcile", help=HELP.gh.project_reconcile)
@dry_run_class("request-plan")
def reconcile_project_cmd(
    project_number: Annotated[
        int | None,
        typer.Option("--project-number", "-n", help="GitHub Projects v2 board number"),
    ] = None,
    state: Annotated[
        str,
        typer.Option("--state", "-s", help="Filter issue/PR states (open, closed, all)"),
    ] = "all",
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.gh.project_reconcile_dry_run),
    ] = False,
    plan_only: Annotated[
        bool,
        typer.Option("--plan", help=HELP.gh.project_reconcile_plan),
    ] = False,
) -> None:
    """Reconcile Status and Priority on the board's cards, listing every change and its source."""
    from devops_cli.github import projects

    if dry_run and plan_only:
        print_error(MESSAGES.roadmap.plan_modes_exclusive.format(modes="--dry-run and --plan"))
        raise typer.Exit(1)
    target_repo = repo or _resolve_repo()
    owner = target_repo.split("/")[0] if "/" in target_repo else "@me"
    if dry_run or is_dry_run():
        template = None if project_number else projects.load_project_template()
        planned = projects.reconcile_dry_run(
            owner, target_repo, project_number, state=state, template=template, writes=not plan_only
        )
        _report_reconcile(planned, target_repo)
        return
    proj_num = _resolve_project_number(owner, target_repo, project_number)
    result = projects.reconcile_project_custom_fields(
        owner=owner,
        repo=target_repo,
        project_number=proj_num,
        mode="plan" if plan_only else "write",
        state=state,
    )
    _report_reconcile(result, target_repo)


@project_app.command("link", help=HELP.gh.project_link)
@dry_run_class("request-plan")
def link_project(
    project_number: Annotated[int, typer.Argument(help="GitHub Projects v2 board number")],
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
            "[green]✓ Enabled[/green]" if w["enabled"] else "[yellow]○ Disabled[/yellow]",
            CONST_PROJECT_WORKFLOW_EXPECTATIONS.get(w["name"], "[dim]not required[/dim]"),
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
        "[green]COMPLIANT[/green]"
        if res.get("views_compliant")
        else "[yellow]DRIFT DETECTED[/yellow]"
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
    except Exception as exc:
        print_warning(f"Views sync skipped or failed: {exc}", safe=True)

    _display_issues_saved_views(target_repo)


@views_app.command("audit", help=HELP.gh.views_audit)
@dry_run_class("request-plan")
def audit_views(
    template_file: Annotated[
        Path | None,
        typer.Option("--template", "-t", help=HELP.gh.project_template_file),
    ] = None,
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
            "[green]FOUND[/green]" if v.name in matching else "[red]MISSING[/red]",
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
    https_badge = "[green]ENFORCED[/green]" if info.https_enforced else "[yellow]DISABLED[/yellow]"
    # GitHub keeps `source` for a workflow build but does not use it, so only a legacy build
    # names its source branch (#5212).
    source = {
        "legacy": f"Source Branch: {info.branch or '—'} (path: {info.path or '—'})\n",
        "workflow": "Source: a GitHub Actions workflow deploys the site\n",
    }.get(info.build_type or "", "")
    print_panel(
        f"Deployment Status: [bold cyan]{info.status.upper()}[/bold cyan]\n"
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


def _run_gh_passthrough(cmd: list[str], *, max_retries: int = 2) -> None:
    """Execute a `gh` command and print its masked stdout, stderr, and exit code unchanged."""
    from devops_cli.security.sanitizer import mask_secrets

    res = run_gh(cmd, check=False, max_retries=max_retries)
    if res.stdout:
        write_stream(mask_secrets(res.stdout), stream="stdout")
    if res.stderr:
        write_stream(mask_secrets(res.stderr), stream="stderr")
    if res.returncode != 0:
        raise typer.Exit(res.returncode)


@issue_app.command("list", help=HELP.gh.issue_list)
@dry_run_class("request-plan")
def issues_list_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
    state: Annotated[
        str, typer.Option("--state", "-s", help="Issue state: open, closed, all")
    ] = "open",
    milestone: Annotated[
        str | None, typer.Option("--milestone", "-m", help="Filter by milestone")
    ] = None,
    label: Annotated[str | None, typer.Option("--label", "-l", help="Filter by label")] = None,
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
    audit = audit_issues_triage(target_repo)
    summary = get_issues_summary(target_repo)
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
        typer.Option("--repo", "-R", help="Target repository"),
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


@issue_app.command("close", help=HELP.gh.issue_close)
@dry_run_class("request-plan")
def issues_close_cmd(
    number: Annotated[int, typer.Argument(min=1, help=HELP.gh.issue_close_number)],
    reason: Annotated[
        IssueCloseReason, typer.Option("--reason", "-r", help=HELP.gh.issue_close_reason)
    ] = IssueCloseReason.COMPLETED,
    comment: Annotated[
        str | None,
        typer.Option("--comment", "-c", help=HELP.gh.issue_close_comment),
    ] = None,
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.gh.issue_close_dry_run)] = False,
) -> None:
    """Close an issue via gh issue close (#5226)."""
    if dry_run or is_dry_run():
        planned = plan_issue_close(number, reason=reason.value, comment=comment, repo=repo)
        render_request_plan(f"Planned requests for devops gh issue close {number}:", planned)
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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Reopen a closed issue via gh issue reopen (#5226)."""
    if dry_run or is_dry_run():
        planned = plan_issue_reopen(number, comment=comment, repo=repo)
        render_request_plan(f"Planned requests for devops gh issue reopen {number}:", planned)
        return
    _run_gh_passthrough(issue_reopen_args(number, comment=comment, repo=repo), max_retries=0)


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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.pr.target_repo)] = None,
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
        typer.Option(
            "--paginate",
            help=(
                "Read every result page. The GitHub session reads each page of a REST GET, so"
                " each page counts as one request; gh keeps the other reads"
            ),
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
        bool,
        typer.Option("--cache", help="Cache response in-memory for subsequent reads"),
    ] = False,
    cache_ttl: Annotated[
        float,
        typer.Option("--cache-ttl", help="Cache TTL in seconds (default 15.0)"),
    ] = 15.0,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Execute a GitHub API request with quota-derived spacing, rate-limit backoff, and optional caching."""
    from devops_cli.github.api_pages import reads_through_session

    if paginate and reads_through_session(
        endpoint, method=method, template=template, cache=cache, gh_flags=ctx.args
    ):
        _api_pages_through_session(endpoint, jq, dry_run=dry_run or is_dry_run())
        return
    args = ["api", endpoint]
    if method:
        args.extend(["-X", method.upper()])
    if paginate:
        args.append("--paginate")
    if jq:
        args.extend(["-q", jq])
    if template:
        args.extend(["-t", template])
    if ctx.args:
        args.extend(ctx.args)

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
    res = run_gh(args, use_cache=cache, cache_ttl=cache_ttl, timeout=timeout)
    if res.returncode != 0:
        from devops_cli.security.sanitizer import mask_secrets

        clean_err = mask_secrets(res.stderr.strip()[:256])
        print_error(f"GitHub API request failed: {clean_err}", safe=True)
        raise typer.Exit(res.returncode)

    if res.stdout:
        from devops_cli.output import write_stream
        from devops_cli.security.sanitizer import mask_secrets

        write_stream(mask_secrets(res.stdout))


def _api_pages_through_session(endpoint: str, jq_filter: str | None, *, dry_run: bool) -> None:
    """Print each page of the REST listing at `endpoint` as the GitHub session reads it, or plan
    its read (#4737)."""
    from devops_cli.github.api_pages import listing_text, session_path
    from devops_cli.security.sanitizer import mask_secrets

    if dry_run:
        from devops_cli.roadmap.request_plan import planned_session_read

        planned = planned_session_read(
            session_path(endpoint),
            f"GitHub API {endpoint}",
            repeat=MESSAGES.roadmap.plan_repeat_page,
        )
        render_request_plan(f"Plan for api ({endpoint})", [planned])
        return
    for text in listing_text(endpoint, jq_filter):
        write_stream(mask_secrets(text))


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

    res = run_gh(["api", "rate_limit"], check=False, quiet=True, use_cache=False)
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


@app.command("status")
@dry_run_class("request-plan")
def gh_status_cmd(
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit structured JSON service status summary"),
    ] = False,
    emit_telemetry: Annotated[
        bool,
        typer.Option(
            "--emit-telemetry",
            help="Emit operational service status metrics over OpenTelemetry to Prometheus",
        ),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Display GitHub published operational status, key components, and active incidents."""
    if dry_run or is_dry_run():
        from devops_cli.telemetry.service_status import service_status_requests

        planned = service_status_requests(("github",))
        resolved = resolve_format(output_format, json_output=json_output)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in planned]}, resolved)
            return
        render_request_plan("Plan for GitHub status", planned)
        return
    from devops_cli.exceptions.telemetry import ServiceStatusError
    from devops_cli.telemetry.service_status import (
        emit_service_status_telemetry,
        fetch_github_status,
        render_statuspage_summary,
    )

    try:
        summary = fetch_github_status()
    except ServiceStatusError as exc:
        print_error(f"Failed to fetch GitHub status: {exc.message}")
        raise typer.Exit(1) from exc

    if emit_telemetry:
        emit_service_status_telemetry(summary, "github")

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(summary.model_dump(), resolved)
        return

    render_statuspage_summary(summary, "GitHub")

    if emit_telemetry:
        print_success("Emitted GitHub service status metrics to Prometheus.")


# =============================================================================
# Command Group: devops gh run
# =============================================================================


def _format_run_status(status: str, conclusion: str) -> str:
    """Format workflow run status badge."""
    upper_conclusion = conclusion.upper()
    if upper_conclusion == "SUCCESS":
        return "[green]✓ Success[/green]"
    if upper_conclusion in {"FAILURE", "TIMED_OUT", "STARTUP_FAILURE"}:
        return f"[bold red]✗ {conclusion}[/bold red]"
    if status.upper() == "COMPLETED":
        return f"[dim]{conclusion or status}[/dim]"
    return f"[yellow]● {status}[/yellow]"


def _format_runs_table_rows(runs: list[dict[str, Any]]) -> list[list[str]]:
    """Format workflow run dictionary entries into table rows."""
    return [
        [
            str(r.get("databaseId", "")),
            str(r.get("name", "")),
            _format_run_status(str(r.get("status", "")), str(r.get("conclusion") or "")),
            str(r.get("headBranch", "")),
            str(r.get("event", "")),
            str(r.get("url", "")),
        ]
        for r in runs
    ]


@run_app.command("list", help=HELP.gh.run_list)
@dry_run_class("request-plan")
def runs_list_cmd(
    limit: Annotated[int, typer.Option("--limit", "-n", help=HELP.options.limit)] = 10,
    branch: Annotated[str | None, typer.Option("--branch", "-b", help="Filter by branch")] = None,
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
    output_format: Annotated[
        TableJsonFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = TableJsonFormat.TABLE,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List recent GitHub Actions workflow runs."""
    if output_format not in {"table", "json"}:
        print_error(f"Unsupported format '{output_format}'. Supported formats: table, json.")
        raise typer.Exit(1)

    target_repo = repo or _resolve_repo()
    if dry_run or is_dry_run():
        from devops_cli.github.run_view import runs_list_requests

        planned = runs_list_requests(limit=limit, branch=branch, repo=target_repo if repo else None)
        if output_format == "json":
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in planned]}, "json")
            return
        render_request_plan(f"Plan for listing workflow runs ({target_repo})", planned)
        return

    cmd = [
        "run",
        "list",
        "--limit",
        str(limit),
        "--json",
        "databaseId,name,status,conclusion,headBranch,event,url",
    ]
    if branch:
        cmd.extend(["--branch", branch])
    if repo:
        cmd.extend(["--repo", target_repo])

    res = run_gh(cmd, check=False, use_cache=True, cache_ttl=10.0)
    if res.returncode != 0:
        from devops_cli.security.sanitizer import mask_secrets

        clean_err = mask_secrets(res.stderr.strip()[:256])
        print_error(f"Failed to list workflow runs: {clean_err}", safe=True)
        raise typer.Exit(res.returncode)

    try:
        runs = json.loads(res.stdout) if res.stdout.strip() else []
    except json.JSONDecodeError:
        runs = []

    if output_format == "json":
        from devops_cli.output import write_stream

        write_stream(json.dumps(runs, indent=2) + "\n")
        return

    print_table(
        title=f"Workflow Runs ({target_repo})",
        columns=["Run ID", "Workflow", "Status", "Branch", "Event", "URL"],
        rows=_format_runs_table_rows(runs),
    )


@run_app.command("view", help=HELP.gh.run_view)
@dry_run_class("request-plan")
def runs_view_cmd(
    run_id: Annotated[int, typer.Argument(help="Workflow run database ID.")],
    log_failed: Annotated[bool, typer.Option("--log-failed", help=HELP.gh.run_log_failed)] = False,
    full_log: Annotated[bool, typer.Option("--log", help=HELP.gh.run_log)] = False,
    job: Annotated[str | None, typer.Option("--job", "-j", help=HELP.gh.run_job)] = None,
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """View details or failure logs of a specific workflow run."""
    from devops_cli.github.run_view import fetch_workflow_run_view, runs_view_requests

    target_repo = repo or _resolve_repo()
    if dry_run or is_dry_run():
        planned = runs_view_requests(
            run_id,
            log_failed=log_failed,
            full_log=full_log,
            job=job,
            repo=target_repo if repo else None,
        )
        render_request_plan(f"Plan for viewing workflow run #{run_id}", planned)
        return

    res = fetch_workflow_run_view(
        run_id,
        log_failed=log_failed,
        full_log=full_log,
        job=job,
        repo=target_repo if repo else None,
        runner=run_gh,
    )
    if res.returncode != 0:
        clean_err = res.stderr.strip()[:256]
        print_error(f"Failed to view workflow run #{run_id}: {clean_err}", safe=True)
        raise typer.Exit(res.returncode)

    if res.stdout:
        from devops_cli.output import write_stream

        write_stream(res.stdout.rstrip() + "\n")


# =============================================================================
# Branch Protection Subcommands
# =============================================================================


@branch_protection_app.command("audit", help=HELP.gh.branch_protection_audit)
@dry_run_class("request-plan")
def audit_branch_protection_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
    branch: Annotated[
        str | None,
        typer.Option("--branch", "-b", help=HELP.gh.branch_protection_branch),
    ] = None,
    policy_file: Annotated[
        Path,
        typer.Option("--policy-file", "-f", help=HELP.gh.branch_protection_policy_file),
    ] = Path(".github/branch-protection.yml"),
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[bool, typer.Option("--json", help=HELP.options.json_output)] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Audit branch protection against declarative policy specifications."""
    target_repo = _resolve_repo(repo)
    try:
        policies = load_branch_protection_policies(policy_file)
    except Exception as exc:
        print_error(f"Failed to load branch protection policies: {exc}")
        raise typer.Exit(1) from exc

    if dry_run or is_dry_run():
        from devops_cli.github.branch_protection import audit_branch_protection_requests

        planned = audit_branch_protection_requests(target_repo, policies, branch=branch)
        resolved = resolve_format(output_format, json_output=json_output)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in planned]}, resolved)
            return
        render_request_plan(f"Plan for auditing branch protection ({target_repo})", planned)
        return

    results = audit_branch_protection(target_repo, policies, branch=branch)

    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        payload = [r.model_dump() for r in results]
        emit_serialized(payload, resolved)
        return

    columns = ["Branch", "Status", "Drift / Findings"]
    rows: list[list[str]] = []
    has_drift = False

    for r in results:
        if r.is_compliant:
            status_text = "[green]COMPLIANT[/green]"
            findings_text = "[green]All protection rules match desired policy[/green]"
        else:
            has_drift = True
            status_text = "[bold red]NON-COMPLIANT[/bold red]"
            findings_text = "\n".join(f"• {msg}" for msg in r.drift_summary)
        rows.append([r.branch, status_text, findings_text])

    print_table(f"Branch Protection Audit ({target_repo})", columns, rows)
    if has_drift:
        print_warning(
            "Branch protection drift detected. Run 'devops gh branch-protection sync' to remediate."
        )
    else:
        print_success("All evaluated branches comply with declarative protection policies!")


@branch_protection_app.command("sync", help=HELP.gh.branch_protection_sync)
@dry_run_class("request-plan")
def sync_branch_protection_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
    branch: Annotated[
        str | None,
        typer.Option("--branch", "-b", help=HELP.gh.branch_protection_branch),
    ] = None,
    policy_file: Annotated[
        Path,
        typer.Option("--policy-file", "-f", help=HELP.gh.branch_protection_policy_file),
    ] = Path(".github/branch-protection.yml"),
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Preview branch protection synchronization without applying mutations",
        ),
    ] = False,
) -> None:
    """Synchronize repository branch protection rules against declarative policy specifications."""
    target_repo = _resolve_repo(repo)
    try:
        policies = load_branch_protection_policies(policy_file)
    except Exception as exc:
        print_error(f"Failed to load branch protection policies: {exc}")
        raise typer.Exit(1) from exc

    if dry_run or is_dry_run():
        from devops_cli.github.branch_protection import sync_branch_protection_requests

        planned = sync_branch_protection_requests(target_repo, policies, branch=branch)
        render_request_plan(f"Plan for synchronizing branch protection ({target_repo})", planned)
        return

    res = sync_branch_protection(target_repo, policies, branch=branch, dry_run=False)
    mode_text = "[yellow][DRY RUN][/yellow] " if res.dry_run else ""
    summary_parts = [
        f"{len(res.synced_branches)} synced ({', '.join(res.synced_branches) or 'none'})",
        f"{len(res.skipped_branches)} skipped ({', '.join(res.skipped_branches) or 'none'})",
    ]
    if res.failed_branches:
        summary_parts.append(
            f"[bold red]{len(res.failed_branches)} failed[/bold red] ({', '.join(res.failed_branches)})"
        )

    msg = (
        f"{mode_text}Branch protection sync complete for {target_repo}: {'; '.join(summary_parts)}."
    )
    if res.failed_branches:
        print_warning(msg)
        raise typer.Exit(1)
    print_success(msg)


# =============================================================================
# GitHub App Token
# =============================================================================


@app.command("app-token", help=HELP.gh.app_token)
@dry_run_class("request-plan")
def app_token_cmd(
    app_name: Annotated[TokenApp, typer.Option("--app", help=HELP.gh.app_token_app)],
    write: Annotated[Path, typer.Option("--write", help=HELP.gh.app_token_write, dir_okay=False)],
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Write an installation token of a GitHub App to a file with mode 0600 (#4897)."""
    from devops_cli.config.constants import CONST_PERM_TOKEN_FILE
    from devops_cli.github.app_token import app_token_plan, write_app_token

    if dry_run or is_dry_run():
        title, planned, notes = app_token_plan(app_name, write)
        render_request_plan(title, planned, notes)
        return
    written = write_app_token(app_name, write)
    print_success(
        MESSAGES.gh_app_token.written.format(
            login=written.login,
            path=written.path,
            mode=CONST_PERM_TOKEN_FILE,
            expires_at=written.expires_at.isoformat(),
        ),
        safe=True,
    )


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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
    mode_text = "[yellow][DRY RUN][/yellow] " if result.dry_run else ""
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


@secret_app.command("list")
@dry_run_class("request-plan")
def list_secrets_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List Actions secrets configured in the repository (names only, values are hidden)."""
    target_repo = _resolve_repo(repo)
    if dry_run or is_dry_run():
        from devops_cli.github.secrets import list_secrets_requests

        planned = list_secrets_requests(target_repo)
        render_request_plan(f"Plan for listing secrets ({target_repo})", planned)
        return

    secrets = list_repository_secrets(target_repo)
    if not secrets:
        print_info(f"No repository secrets found for {target_repo}.")
        return

    columns = ["#", "Secret Name"]
    rows = [[str(idx + 1), s] for idx, s in enumerate(secrets)]
    print_table(f"Repository Secrets ({target_repo})", columns, rows)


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
    repo: Annotated[str | None, typer.Option("--repo", "-R", help="Target repository")] = None,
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
        f"Generated: [cyan]{report.generated_at}[/cyan]\n"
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
