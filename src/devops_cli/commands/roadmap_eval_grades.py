"""`devops roadmap eval grades`: the job grade of each roadmap workflow from Loki (#5165).

The `eval` group scores a job on a golden set; this command scores each job on its live result
lines. The report lives in `roadmap/job_grade_report.py` and the grade table in
`roadmap/job_grade.py`. For stage and implement it also gives the verdicts of the bot pull
requests from GitHub (`roadmap/pr_verdict.py`, #5968). With `--dry-run` it sends no request and
prints the queries and the GitHub search.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Annotated

import typer

from devops_cli.config.constants import CONST_OUTPUT_FORMAT_TABLE
from devops_cli.dry_run import PlannedRequest, dry_run_class, is_dry_run, render_request_plan
from devops_cli.http.urls import service_base_url
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import write_stdout
from devops_cli.output.serialization import SerializationFormat, emit_serialized, resolve_format
from devops_cli.roadmap.job_grade import GradeWindow
from devops_cli.roadmap.job_grade_report import GradeBy

if TYPE_CHECKING:
    from devops_cli.github.repo_ref import RepoRef


def _print_plan(
    window: GradeWindow,
    repo: RepoRef | None,
    url: str,
    *,
    by_model: bool = False,
    by_effort: bool = False,
    by_branch_runs: bool = False,
    prometheus_url: str | None = None,
) -> None:
    from devops_cli.config.settings import load_settings
    from devops_cli.roadmap.job_grade_report import (
        plan_grade_queries,
        plan_prometheus_baseline_query,
        plan_verdict_search,
    )
    from devops_cli.roadmap.pr_verdict import plan_verdict_request

    queries = plan_grade_queries(
        window, repo, by_model=by_model, by_effort=by_effort, by_branch_runs=by_branch_runs
    )
    endpoint = f"{url.strip().rstrip('/')}/loki/api/v1/query"
    render_request_plan(
        MESSAGES.roadmap.grades_dry_run.format(count=len(queries), url=url),
        [
            PlannedRequest(method="GET", target=f"{endpoint}?query={query.expr}")
            for query in queries
        ],
    )
    resolved_prom = prometheus_url or load_settings().prometheus.url
    if resolved_prom:
        prom_endpoint = f"{str(resolved_prom).strip().rstrip('/')}/api/v1/query"
        render_request_plan(
            f"Then read recorded 28-day baseline limits and efficiency signals from {resolved_prom}:",
            [
                PlannedRequest(
                    method="GET",
                    target=f"{prom_endpoint}?query={plan_prometheus_baseline_query(repo)}",
                )
            ],
        )
    search = plan_verdict_search(window, repo)
    if search is None:
        write_stdout(MESSAGES.roadmap.grades_verdicts_unread + "\n")
        return
    render_request_plan(MESSAGES.roadmap.grades_dry_run_verdicts, [plan_verdict_request(search)])


@dry_run_class("request-plan")
def grades_cmd(
    repo: Annotated[str | None, typer.Option("--repo", help=HELP.roadmap.eval_grades_repo)] = None,
    window: Annotated[
        GradeWindow, typer.Option("--window", help=HELP.roadmap.eval_grades_window)
    ] = GradeWindow.D7,
    loki_url: Annotated[
        str | None, typer.Option("--loki-url", help=HELP.roadmap.eval_grades_loki_url)
    ] = None,
    prometheus_url: Annotated[
        str | None,
        typer.Option("--prometheus-url", help=HELP.roadmap.eval_grades_prometheus_url),
    ] = None,
    by_model: Annotated[
        bool, typer.Option("--by-model", help=HELP.roadmap.eval_grades_by_model)
    ] = False,
    by: Annotated[
        GradeBy | None,
        typer.Option("--by", help=HELP.roadmap.eval_grades_by, case_sensitive=False),
    ] = None,
    since_version: Annotated[
        str | None,
        typer.Option("--since-version", help=HELP.roadmap.eval_grades_since_version),
    ] = None,
    output_format: Annotated[
        SerializationFormat,
        typer.Option("--format", "-f", help=HELP.options.format_type, case_sensitive=False),
    ] = SerializationFormat.TABLE,
    json_output: Annotated[
        bool, typer.Option("--json", "-j", help=HELP.options.json_output)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.eval_grades_dry_run)
    ] = False,
) -> None:
    """Print the job grade of each roadmap workflow from its result lines in Loki, and the
    verdicts of the bot pull requests of stage and implement from GitHub."""
    from devops_cli.github.repo_ref import RepoRef
    from devops_cli.k8s.logql import resolve_loki_url
    from devops_cli.roadmap.job_grade_report import grade_report, render_grade_report

    if loki_url is not None:
        service_base_url(loki_url, "--loki-url")
    if prometheus_url is not None:
        service_base_url(prometheus_url, "--prometheus-url")
    fmt = resolve_format(output_format, json_output=json_output)
    ref = RepoRef(repo) if repo is not None else None
    url = resolve_loki_url(loki_url)
    by_effort, by_branch_runs = by is GradeBy.EFFORT, by is GradeBy.BRANCH_RUNS
    if dry_run or is_dry_run():
        _print_plan(
            window,
            ref,
            url,
            by_model=by_model,
            by_effort=by_effort,
            by_branch_runs=by_branch_runs,
            prometheus_url=prometheus_url,
        )
        return
    if since_version is not None:
        from devops_cli.roadmap.version_compare import (
            build_since_version_report,
            read_result_lines,
            render_since_version_report,
        )

        now = datetime.now(UTC)
        attempts = read_result_lines(url, start=now - timedelta(days=28), end=now, repo=ref)
        version_report = build_since_version_report(
            attempts, target_version=since_version, repo=ref, now=now
        )
        if fmt == CONST_OUTPUT_FORMAT_TABLE:
            write_stdout(render_since_version_report(version_report))
            return
        emit_serialized(version_report.model_dump(mode="json"), fmt)
        return
    report = grade_report(
        window,
        ref,
        url,
        by_model=by_model,
        by_effort=by_effort,
        by_branch_runs=by_branch_runs,
        prometheus_url=prometheus_url,
    )
    if fmt == CONST_OUTPUT_FORMAT_TABLE:
        write_stdout(render_grade_report(report))
        return
    emit_serialized(report.model_dump(mode="json"), fmt)
