"""`devops roadmap step pages-health`: audit Pages deploy health and 404 links (#5154).

A run writes one `pages_health` result line, and a run that an error stops writes
`result=failed` (#8889).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from devops_cli.commands.roadmap_shared import SkipIfPausedOption, _skip_scheduled_run_if_paused
from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, write_stdout

if TYPE_CHECKING:
    from devops_cli.roadmap.steps.pages_health import PagesHealthResult


def _repository(repo: str | None) -> str:
    """`--repo`, or the origin of the checkout, which reads no network."""
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return target


@dry_run_class("request-plan")
def pages_health_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_pages_health_confirm)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_pages_health_dry_run)
    ] = False,
    skip_if_paused: SkipIfPausedOption = False,
) -> None:
    """Inspect GitHub Pages deployment health and internal 404 links (#5154)."""
    if dry_run and confirm:
        print_error(MESSAGES.roadmap.plan_modes_exclusive.format(modes="--dry-run and --confirm"))
        raise typer.Exit(1)

    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.request_plan import render_dry_run
    from devops_cli.roadmap.steps.pages_health import dry_run_pages_health

    target = _repository(repo)
    if dry_run or is_dry_run():
        planned = dry_run_pages_health(target)
        render_dry_run("pages-health", target, planned.requests, planned.write_requests)
        return
    _skip_scheduled_run_if_paused(skip_if_paused)

    try:
        with (
            job_lines_to_stderr(),
            request_scope(repo=target, row="pages_health"),
        ):
            result = _run_with_result_line(target, confirm)
    except DevOpsCLIError as exc:
        print_error(f"Could not audit Pages health: {exc}", safe=True)
        raise typer.Exit(1) from exc

    write_stdout(result.to_json() + "\n")


def _run_with_result_line(target: str, confirm: bool) -> PagesHealthResult:
    """`run_pages_health`, with the one result line of the run (#8889): `failed` when an error
    stops the run, else the outcome of the reconcile. Mode `off` writes no line."""
    from devops_cli.roadmap.finding_issues import log_finding_step_result
    from devops_cli.roadmap.job_result import FindingStepResult, RoadmapJob, log_job_result
    from devops_cli.roadmap.steps.pages_health import run_pages_health

    try:
        result = run_pages_health(target, confirm=confirm)
    except Exception:
        log_job_result(RoadmapJob.PAGES_HEALTH, target, None, FindingStepResult.FAILED.value)
        raise
    if result.mode != "off":
        log_finding_step_result(
            RoadmapJob.PAGES_HEALTH,
            target,
            groups=len(result.groups),
            plan=result.plan,
            writes=result.mode == "on" and confirm,
        )
    return result
