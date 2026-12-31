"""`devops roadmap step grade-check`: evaluate held grades and manage workflow issues (#5173)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.commands.roadmap_shared import SkipIfPausedOption, _skip_scheduled_run_if_paused
from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.http.urls import service_base_url
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, write_stdout


def _repositories(repo: str | None, run_all: bool) -> list[str]:
    if run_all and repo is not None:
        print_error("Pass either --repo or --all, not both.")
        raise typer.Exit(1)
    if run_all:
        from devops_cli.config.settings import load_settings

        repos = [str(r) for r in load_settings().service.repos]
        if not repos:
            print_error("No repositories configured under service.repos.")
            raise typer.Exit(1)
        return repos
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return [target]


@dry_run_class("request-plan")
def grade_check_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    run_all: Annotated[bool, typer.Option("--all", help=HELP.roadmap.step_grade_check_all)] = False,
    loki_url: Annotated[
        str | None, typer.Option("--loki-url", help=HELP.roadmap.step_grade_check_loki_url)
    ] = None,
    prometheus_url: Annotated[
        str | None,
        typer.Option("--prometheus-url", help=HELP.roadmap.step_grade_check_prometheus_url),
    ] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_grade_check_confirm)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_grade_check_dry_run)
    ] = False,
    skip_if_paused: SkipIfPausedOption = False,
) -> None:
    """Evaluate held grades and file, edit, or close one issue per workflow (#5173)."""
    if dry_run and confirm:
        print_error(MESSAGES.roadmap.plan_modes_exclusive.format(modes="--dry-run and --confirm"))
        raise typer.Exit(1)

    if loki_url is not None:
        service_base_url(loki_url, "--loki-url")
    if prometheus_url is not None:
        service_base_url(prometheus_url, "--prometheus-url")

    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.request_plan import render_dry_run
    from devops_cli.roadmap.steps.grade_check import dry_run_grade_check, run_grade_check

    targets = _repositories(repo, run_all)
    if dry_run or is_dry_run():
        for target in targets:
            planned = dry_run_grade_check(target, loki_url=loki_url, prometheus_url=prometheus_url)
            render_dry_run("grade-check", target, planned.requests, planned.write_requests)
        return
    _skip_scheduled_run_if_paused(skip_if_paused)

    try:
        with job_lines_to_stderr():
            for target in targets:
                with request_scope(repo=target, row="grade_check"):
                    result = run_grade_check(
                        target, loki_url=loki_url, prometheus_url=prometheus_url, confirm=confirm
                    )
                write_stdout(f"{result.to_json()}\n")
    except DevOpsCLIError as exc:
        print_error(f"Could not run grade-check: {exc}", safe=True)
        raise typer.Exit(1) from exc
