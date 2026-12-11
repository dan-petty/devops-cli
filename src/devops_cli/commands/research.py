"""The research agent: read what the project pins and watch the upstream of each pin (#3896)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.ai.web_search import web_search
from devops_cli.config.constants import CONST_OUTPUT_FORMAT_TABLE
from devops_cli.config.defaults import DEFAULT_RENOVATE_REPORT_PATH
from devops_cli.config.settings import load_settings
from devops_cli.core.cli import new_typer
from devops_cli.core.process import github_token
from devops_cli.core.repo import find_repo_root
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
from devops_cli.dry_run.state import is_dry_run
from devops_cli.exceptions.git import (
    GitHubRateLimitError,
    GitHubUnauthenticatedError,
    GitHubUnreadError,
)
from devops_cli.exceptions.research import InventoryError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, print_info, print_table, print_warning, write_stdout
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.research.advisories import advisory_requests, find_advisories
from devops_cli.research.github_advisories import GitHubAdvisoryClient
from devops_cli.research.mapping import mapped_inventory
from devops_cli.research.models import AdvisoryReport, ReleaseReport
from devops_cli.research.releases import build_release_report, release_requests
from devops_cli.research.render import renderer_for
from devops_cli.research.watch import read_watch_list
from devops_cli.telemetry import trace_span

app = new_typer(
    help=HELP.research.app,
    no_args_is_help=True,
)


@app.callback()
def research() -> None:
    """Keep the group a group while it holds one command: `devops research inventory`."""


@app.command("inventory", help=HELP.research.inventory)
@dry_run_class("no-external-request")
@trace_span("research.inventory")
def inventory(
    root: Annotated[
        Path | None,
        typer.Option("--root", help=HELP.research.inventory_root),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help=HELP.options.json_output),
    ] = False,
    render: Annotated[
        bool,
        typer.Option("--render", help=HELP.research.inventory_render),
    ] = False,
) -> None:
    """List every pin of the project."""
    # The render starts helm and reads a chart source over the network, so only the run that asks
    # for it builds the renderer; a dry run sends no external request and builds none.
    renderer = renderer_for() if render and not is_dry_run() else None
    result = mapped_inventory(find_repo_root(root), renderer=renderer)
    resolved = resolve_format(output_format, json_output=json_output)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(result.model_dump(mode="json"), resolved)
        return

    messages = MESSAGES.research
    print_table(
        messages.inventory_title,
        [
            (messages.kind_column, "accent"),
            messages.ecosystem_column,
            messages.name_column,
            messages.version_column,
            messages.location_column,
        ],
        [
            [c.kind.value, c.ecosystem.value, c.name, c.version, f"{c.file}:{c.line}"]
            for c in result.components
        ],
    )
    print_info(
        messages.inventory_summary.format(
            total=result.summary.total, unknown=result.summary.unknown
        )
    )


@app.command("advisories", help=HELP.research.advisories)
@dry_run_class("request-plan")
@trace_span("research.advisories")
def advisories(
    root: Annotated[
        Path | None,
        typer.Option("--root", help=HELP.research.inventory_root),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help=HELP.options.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List the advisories that affect the pins of the project."""
    repo_root = find_repo_root(root)
    inventory = mapped_inventory(repo_root)
    watch = read_watch_list(repo_root)
    resolved = resolve_format(output_format, json_output=json_output)
    if dry_run or is_dry_run():
        planned = advisory_requests(inventory, watch)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized({"dry_run": True, "requests": [r.__dict__ for r in planned]}, resolved)
        else:
            render_request_plan(MESSAGES.research.advisories_plan, planned)
        return

    report = find_advisories(
        inventory, watch=watch, github=GitHubAdvisoryClient(token=_optional_github_token())
    )
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(mode="json"), resolved)
    else:
        _print_advisories(report)
    if report.failures or report.kev_failure:
        raise typer.Exit(code=1)


def _optional_github_token() -> str | None:
    """The GitHub token of the session, or None. The advisories are public, so a run with no token
    works within the lower rate limit of GitHub."""
    try:
        return github_token()
    except GitHubUnauthenticatedError, GitHubUnreadError, GitHubRateLimitError:
        return None


def _print_advisories(report: AdvisoryReport) -> None:
    messages = MESSAGES.research
    if report.findings:
        print_table(
            messages.advisories_title,
            [
                (messages.name_column, "accent"),
                messages.version_column,
                messages.advisory_column,
                messages.severity_column,
                messages.exploited_column,
                messages.affected_column,
                messages.fixed_column,
            ],
            [
                [
                    f.component.name,
                    f.component.version,
                    f.advisory_id,
                    f.severity,
                    messages.exploited_yes if f.exploited else "",
                    f.affected_range,
                    f.fixed_version,
                ]
                for f in report.findings
            ],
        )
    summary = report.summary
    print_info(
        messages.advisories_summary.format(
            findings=summary.findings,
            packages=summary.with_findings,
            queried=summary.queried,
            exploited=summary.exploited,
            unpinned=summary.unpinned,
            not_covered=sum(summary.not_covered.values()),
        )
    )
    _print_failures(report)


def _print_failures(report: AdvisoryReport) -> None:
    messages = MESSAGES.research
    for failure in report.failures:
        print_error(
            messages.advisories_failure.format(
                name=failure.name,
                version=failure.version,
                advisory=failure.advisory_id or messages.advisories_query,
                reason=failure.reason,
            )
        )
    if report.kev_failure:
        print_error(messages.advisories_kev_failure.format(reason=report.kev_failure))


@app.command("sweep", help=HELP.research.sweep)
@dry_run_class("request-plan")
@trace_span("research.sweep")
def sweep(
    root: Annotated[
        Path | None,
        typer.Option("--root", help=HELP.research.inventory_root),
    ] = None,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.research.sweep_repo),
    ] = None,
    confirm: Annotated[
        bool,
        typer.Option("--confirm", help=HELP.research.sweep_confirm),
    ] = False,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help=HELP.options.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """File one intake candidate for each actionable finding that no issue carries."""
    from devops_cli.ai.client.factory import get_task_model
    from devops_cli.core.repo import get_repo_origin_name
    from devops_cli.research.judge import judge_limits_from_settings
    from devops_cli.research.sweep import (
        digest_lines,
        record_open_findings,
        run_sweep,
        sweep_dry_run,
    )
    from devops_cli.roadmap.intake.intake_model import build_intake_model
    from devops_cli.roadmap.stores import store as roadmap_store

    checkout = find_repo_root(root)
    target = repo or get_repo_origin_name(checkout)
    if not target or "/" not in target:
        print_error(MESSAGES.review.hand_off_no_repo, prefix=False)
        raise typer.Exit(1)
    inventory = mapped_inventory(checkout)
    watch = read_watch_list(checkout)
    resolved = resolve_format(output_format, json_output=json_output)
    if dry_run or is_dry_run():
        planned = sweep_dry_run(inventory, target, watch)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized(planned.model_dump(mode="json"), resolved)
        else:
            numbered = [f"{n:>3}. {line}" for n, line in enumerate(planned.requests, start=1)]
            write_stdout("\n".join([MESSAGES.research.sweep_dry_run_title, *numbered]) + "\n")
        return

    found = find_advisories(
        inventory, watch=watch, github=GitHubAdvisoryClient(token=_optional_github_token())
    )
    settings = load_settings()
    research_settings = settings.research
    releases = build_release_report(
        inventory,
        watch=watch,
        report_path=checkout / DEFAULT_RENOVATE_REPORT_PATH,
        missing_report_ok=True,
        max_requests_per_sweep=research_settings.max_requests_per_sweep,
    )
    swept = run_sweep(
        found,
        repo=target,
        store=roadmap_store.get_roadmap_store(target),
        model=build_intake_model(),
        confirm=confirm,
        releases=releases,
        max_candidates=research_settings.max_candidates_per_sweep,
        inventory=inventory,
        judge_model_factory=lambda: get_task_model("chat"),
        judge_limits=judge_limits_from_settings(settings),
    )
    # A lookup with no answer makes the count incomplete: a gauge of zero would hide a finding.
    if not found.failures:
        record_open_findings(swept)
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(swept.model_dump(mode="json"), resolved)
    else:
        for line in digest_lines(swept):
            print_info(line, prefix=False)
        if found.failures:
            print_info(MESSAGES.research.sweep_incomplete.format(count=len(found.failures)))
    _print_failures(found)
    if found.failures:
        raise typer.Exit(code=1)


def _print_releases(report: ReleaseReport) -> None:
    messages = MESSAGES.research
    if report.renovate:
        print_table(
            messages.releases_title,
            [
                (messages.name_column, "accent"),
                messages.version_column,
                messages.releases_new_version_column,
                messages.releases_notes_column,
            ],
            [
                [r.name, r.current_version, r.new_version, r.release_notes_url]
                for r in report.renovate
            ],
        )
    if report.eol:
        print_table(
            messages.releases_eol_title,
            [
                (messages.name_column, "accent"),
                messages.version_column,
                messages.releases_product_column,
                messages.releases_eol_from_column,
                messages.releases_status_column,
            ],
            [[e.name, e.version, e.product, e.eol_from, e.status] for e in report.eol],
        )
    print_info(
        messages.releases_summary.format(
            renovate=len(report.renovate),
            behind=sum(1 for row in report.renovate if row.behind),
            eol=sum(1 for row in report.eol if row.is_eol),
            requests_made=report.requests_made,
            request_limit=report.request_limit,
        )
    )
    if report.limit_reached:
        print_warning(
            messages.releases_limit_warning.format(
                made=report.requests_made, limit=report.request_limit
            )
        )


@app.command("releases", help=HELP.research.releases)
@dry_run_class("request-plan")
@trace_span("research.releases")
def releases(
    root: Annotated[
        Path | None,
        typer.Option("--root", help=HELP.research.inventory_root),
    ] = None,
    report: Annotated[
        Path | None,
        typer.Option("--report", help=HELP.research.releases_report),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help=HELP.options.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """List upstream release rows and `endoflife.date` end-of-life checks."""
    repo_root = find_repo_root(root)
    inventory = mapped_inventory(repo_root)
    watch = read_watch_list(repo_root)
    max_requests = load_settings().research.max_requests_per_sweep
    resolved = resolve_format(output_format, json_output=json_output)
    if dry_run or is_dry_run():
        planned = release_requests(inventory, watch, max_requests_per_sweep=max_requests)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized(
                {"dry_run": True, "requests": [req.__dict__ for req in planned]},
                resolved,
            )
        else:
            render_request_plan(MESSAGES.research.releases_plan, planned)
        return

    explicit_report = report is not None
    report_path = report if report is not None else repo_root / DEFAULT_RENOVATE_REPORT_PATH
    try:
        built = build_release_report(
            inventory,
            watch=watch,
            report_path=report_path,
            missing_report_ok=not explicit_report,
            max_requests_per_sweep=max_requests,
        )
    except InventoryError as exc:
        print_error(str(exc), prefix=False)
        raise typer.Exit(1) from exc
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(built.model_dump(mode="json"), resolved)
    else:
        _print_releases(built)
    if built.failures:
        raise typer.Exit(code=1)


def _print_ingest(report: object) -> None:
    from devops_cli.research.ingest import IngestReport

    typed = report if isinstance(report, IngestReport) else IngestReport()
    messages = MESSAGES.research
    print_table(
        messages.ingest_title,
        [
            (messages.ingest_source_column, "accent"),
            messages.kind_column,
            messages.ingest_points_column,
            messages.releases_status_column,
        ],
        [
            [row.source_id, row.kind.value, str(row.points_upserted), row.status]
            for row in typed.results
        ],
    )
    print_info(
        messages.ingest_summary.format(
            total_points=typed.total_points,
            sources=len(typed.results),
            failures=typed.failures,
        )
    )
    for row in typed.results:
        if row.status == "failed" and row.reason:
            print_error(f"{row.source_id}: {row.reason}", prefix=False)


@app.command("ingest", help=HELP.research.ingest)
@dry_run_class("request-plan")
@trace_span("research.ingest")
def ingest(
    root: Annotated[
        Path | None,
        typer.Option("--root", help=HELP.research.inventory_root),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help=HELP.options.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Ingest curated security notices and best-practice docs into `ResearchStore`."""
    from devops_cli.ai.research.store import build_research_store
    from devops_cli.exceptions.research import ResearchSourceError
    from devops_cli.exceptions.security import SSRFBlockedError
    from devops_cli.research.ingest import ingest_dry_run, ingest_sources
    from devops_cli.research.sources import read_source_list

    repo_root = find_repo_root(root)
    resolved = resolve_format(output_format, json_output=json_output)
    try:
        source_list = read_source_list(repo_root)
    except (ResearchSourceError, SSRFBlockedError) as exc:
        print_error(str(exc), prefix=False)
        raise typer.Exit(1) from exc

    if dry_run or is_dry_run():
        planned = ingest_dry_run(source_list)
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized(
                {"dry_run": True, "requests": [req.__dict__ for req in planned]},
                resolved,
            )
        else:
            render_request_plan(MESSAGES.research.ingest_plan, planned)
        return

    report = ingest_sources(source_list, build_research_store())
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(report.model_dump(mode="json"), resolved)
    else:
        _print_ingest(report)
    if report.failures:
        raise typer.Exit(code=1)


def _measure_payload(measure: object, questions: list[str]) -> dict[str, object]:
    from devops_cli.roadmap.research_measure import ResearchMeasure

    typed = measure if isinstance(measure, ResearchMeasure) else None
    if typed is None:
        return {"questions": questions, "total_questions": 0}
    total = typed.total_questions
    return {
        "questions": questions,
        "total_questions": total,
        "candidate_hits": typed.candidate_hits,
        "candidate_hit_rate": typed.candidate_hit_rate,
        "candidate_requests": typed.candidate_requests,
        "candidate_requests_per_question": (typed.candidate_requests / total if total else 0.0),
        "candidate_elapsed_seconds": typed.candidate_elapsed_seconds,
        "baseline_hits": typed.baseline_hits,
        "baseline_hit_rate": typed.baseline_hit_rate,
        "baseline_requests": typed.baseline_requests,
        "baseline_requests_per_question": (typed.baseline_requests / total if total else 0.0),
        "baseline_elapsed_seconds": typed.baseline_elapsed_seconds,
    }


@app.command("measure", help=HELP.research.measure)
@dry_run_class("request-plan")
@trace_span("research.measure")
def measure(
    issue: Annotated[
        int,
        typer.Option("--issue", help=HELP.research.measure_issue, min=1),
    ] = 3877,
    repo: Annotated[
        str | None,
        typer.Option("--repo", "-R", help=HELP.research.sweep_repo),
    ] = None,
    root: Annotated[
        Path | None,
        typer.Option("--root", help=HELP.research.inventory_root),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool,
        typer.Option("--json", "-j", help=HELP.options.json_output),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Measure the Qdrant research index against web search on up to 10 recorded questions."""
    from devops_cli.core.repo import get_repo_origin_name
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.ask_tools import research_ask
    from devops_cli.roadmap.page_fetch import PageFetch
    from devops_cli.roadmap.research_measure import measure_research, recorded_questions

    target = repo or get_repo_origin_name(find_repo_root(root))
    if not target or "/" not in target:
        print_error(MESSAGES.review.hand_off_no_repo, prefix=False)
        raise typer.Exit(1)

    resolved = resolve_format(output_format, json_output=json_output)
    planned = [
        PlannedRequest(
            method="GET",
            target=f"repos/{target}/issues/{issue}/comments",
            repeat="for each page",
        ),
        PlannedRequest(
            method="POST",
            target="qdrant/devops_research",
            repeat="for each recorded question",
        ),
        PlannedRequest(
            method="GET",
            target="search.providers",
            repeat="for each recorded question",
        ),
    ]
    if dry_run or is_dry_run():
        if resolved != CONST_OUTPUT_FORMAT_TABLE:
            emit_serialized(
                {"dry_run": True, "requests": [req.__dict__ for req in planned]},
                resolved,
            )
        else:
            render_request_plan(MESSAGES.research.measure_plan, planned)
        return

    comments = get_github_session().client.list_issue_comments(target, issue)
    dated_comments = [
        (comment.body, comment.created_at) for comment in comments if comment.created_at is not None
    ]
    questions = recorded_questions(dated_comments)
    if not questions:
        print_warning(MESSAGES.research.measure_no_questions.format(repo=target, issue=issue))
    ask = research_ask(PageFetch("refine"), search_fn=web_search)
    if ask is None:
        raise typer.Exit(1)
    result = measure_research(questions, ask=ask, search_fn=web_search)
    question_texts = [q.question for q in questions]
    if resolved != CONST_OUTPUT_FORMAT_TABLE:
        emit_serialized(_measure_payload(result, question_texts), resolved)
    else:
        write_stdout("\n".join(result.to_markdown_lines()) + "\n")
