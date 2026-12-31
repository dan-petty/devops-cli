"""`devops roadmap step usage-errors`: reconcile CLI usage-error proposals from Loki (#8887)."""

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


def _repository(repo: str | None) -> str:
    """`--repo`, or the origin of the checkout, without reading the network."""
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return target


@dry_run_class("request-plan")
def usage_errors_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    loki_url: Annotated[
        str | None, typer.Option("--loki-url", help=HELP.roadmap.step_usage_errors_loki_url)
    ] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_usage_errors_confirm)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_usage_errors_dry_run)
    ] = False,
    skip_if_paused: SkipIfPausedOption = False,
) -> None:
    """Reconcile ranked CLI usage-error proposals from Loki into finding issues (#8887)."""
    if dry_run and confirm:
        print_error(MESSAGES.roadmap.plan_modes_exclusive.format(modes="--dry-run and --confirm"))
        raise typer.Exit(1)

    if loki_url is not None:
        service_base_url(loki_url, "--loki-url")

    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.request_plan import render_dry_run
    from devops_cli.roadmap.steps.usage_errors import dry_run_usage_errors, run_usage_errors

    target = _repository(repo)
    if dry_run or is_dry_run():
        planned = dry_run_usage_errors(target, loki_url=loki_url)
        render_dry_run("usage-errors", target, planned.requests, planned.write_requests)
        return
    _skip_scheduled_run_if_paused(skip_if_paused)

    try:
        with (
            job_lines_to_stderr(),
            request_scope(repo=target, row="usage_errors"),
        ):
            result = run_usage_errors(target, loki_url=loki_url, confirm=confirm)
    except DevOpsCLIError as exc:
        print_error(f"Could not reconcile usage errors: {exc}", safe=True)
        raise typer.Exit(1) from exc

    write_stdout(result.to_json() + "\n")
