"""`devops roadmap step outcome-fit`: weekly Phase B outcome fit and draft PR (#9117)."""

from __future__ import annotations

from typing import Annotated

import typer

from devops_cli.commands.roadmap_shared import SkipIfPausedOption, _skip_scheduled_run_if_paused
from devops_cli.commands.roadmap_step_grade_check import _repositories
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.http.urls import service_base_url
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, write_stdout


@dry_run_class("request-plan")
def outcome_fit_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    run_all: Annotated[bool, typer.Option("--all", help=HELP.roadmap.step_outcome_fit_all)] = False,
    loki_url: Annotated[
        str | None, typer.Option("--loki-url", help=HELP.roadmap.step_outcome_fit_loki_url)
    ] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_outcome_fit_confirm)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_outcome_fit_dry_run)
    ] = False,
    skip_if_paused: SkipIfPausedOption = False,
) -> None:
    """Run the weekly outcome fit across jobs holding 80% for 3 daily checks (#9117)."""
    if dry_run and confirm:
        print_error(MESSAGES.roadmap.plan_modes_exclusive.format(modes="--dry-run and --confirm"))
        raise typer.Exit(1)

    if loki_url is not None:
        service_base_url(loki_url, "--loki-url")

    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.request_plan import render_dry_run
    from devops_cli.roadmap.steps.outcome_fit import dry_run_outcome_fit, run_outcome_fit

    targets = _repositories(repo, run_all)
    if dry_run or is_dry_run():
        for target in targets:
            planned = dry_run_outcome_fit(target, loki_url=loki_url)
            render_dry_run("outcome-fit", target, planned.requests, planned.write_requests)
        return
    _skip_scheduled_run_if_paused(skip_if_paused)

    try:
        with job_lines_to_stderr():
            for target in targets:
                with request_scope(repo=target, row="outcome_fit"):
                    result = run_outcome_fit(target, loki_url=loki_url, confirm=confirm)
                write_stdout(f"{result.to_json()}\n")
    except DevOpsCLIError as exc:
        print_error(f"Could not run outcome-fit: {exc}", safe=True)
        raise typer.Exit(1) from exc
