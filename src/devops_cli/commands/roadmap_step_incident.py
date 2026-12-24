"""`devops roadmap step incident`: evaluate the Alertmanager triggers of the cluster outside the
rounds of the Service (#9469, ADR 0069).

CronJob `roadmap-incident` runs it every 10 minutes. A failed read prints one error line and exits
1, so the Job ends `Failed`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import httpx2
import typer

from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, write_stdout


@dry_run_class("request-plan")
def incident_cmd(
    repo: Annotated[
        str | None, typer.Option("--repo", "-R", help=HELP.roadmap.step_incident_repo)
    ] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_incident_confirm)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_incident_dry_run)
    ] = False,
    slo_dir: Annotated[
        Path | None, typer.Option("--slo-dir", help=HELP.roadmap.step_incident_slo_dir)
    ] = None,
) -> None:
    """Evaluate the Alertmanager triggers of the cluster and open or comment on their incident
    issues (#9469)."""
    if dry_run and confirm:
        print_error(MESSAGES.roadmap.plan_modes_exclusive.format(modes="--dry-run and --confirm"))
        raise typer.Exit(1)

    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.request_plan import render_dry_run
    from devops_cli.roadmap.steps.incident import (
        alert_issue_repository,
        dry_run_incident_step,
        incident_repository,
        run_incident_step,
    )

    target = incident_repository(repo)
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name or set service.repos.")
        raise typer.Exit(1)
    try:
        issue_repo = alert_issue_repository(repo)
    except ConfigurationError as exc:
        print_error(str(exc), safe=True)
        raise typer.Exit(1) from exc
    if dry_run or is_dry_run():
        planned = dry_run_incident_step(target, issue_repo=issue_repo)
        render_dry_run("incident", target, planned.requests, planned.write_requests)
        return

    try:
        with request_scope(repo=target, row="incident"):
            result = run_incident_step(
                target, issue_repo=issue_repo, confirm=confirm, slo_dir=slo_dir
            )
    except (DevOpsCLIError, httpx2.HTTPError) as exc:
        print_error(f"Could not evaluate the incident triggers: {exc}", safe=True)
        raise typer.Exit(1) from exc

    write_stdout(result.to_json() + "\n")
