"""`devops roadmap step release-check`: check the logs and metrics of a release after it goes live
(#12179).

CronJob `roadmap-release-check` runs it two times each hour. A failed read prints one error line and
exits 1, so the Job ends `Failed`. A release that does not pass is no error of the step: it exits 0.
"""

from __future__ import annotations

from typing import Annotated

import httpx2
import typer

from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.http.urls import service_base_url
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, write_stdout


@dry_run_class("request-plan")
def release_check_cmd(
    loki_url: Annotated[
        str | None, typer.Option("--loki-url", help=HELP.roadmap.step_release_check_loki_url)
    ] = None,
    prometheus_url: Annotated[
        str | None,
        typer.Option("--prometheus-url", help=HELP.roadmap.step_release_check_prometheus_url),
    ] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_release_check_confirm)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_release_check_dry_run)
    ] = False,
) -> None:
    """Check the logs and metrics of the release that went live 30 minutes ago (#12179)."""
    if dry_run and confirm:
        print_error(MESSAGES.roadmap.plan_modes_exclusive.format(modes="--dry-run and --confirm"))
        raise typer.Exit(1)
    if loki_url is not None:
        service_base_url(loki_url, "--loki-url")
    if prometheus_url is not None:
        service_base_url(prometheus_url, "--prometheus-url")

    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.request_plan import render_dry_run
    from devops_cli.roadmap.steps.release_check import (
        dry_run_release_check,
        release_repository,
        run_release_check,
    )

    try:
        repo = release_repository()
        if dry_run or is_dry_run():
            planned = dry_run_release_check(repo, loki_url=loki_url, prometheus_url=prometheus_url)
            render_dry_run("release-check", repo, planned.requests, planned.write_requests)
            return
        with request_scope(repo=repo, row="release_check"):
            result = run_release_check(
                repo, loki_url=loki_url, prometheus_url=prometheus_url, confirm=confirm
            )
    except (DevOpsCLIError, httpx2.HTTPError) as exc:
        print_error(f"Could not check the live release: {exc}", safe=True)
        raise typer.Exit(1) from exc

    write_stdout(result.to_json() + "\n")
