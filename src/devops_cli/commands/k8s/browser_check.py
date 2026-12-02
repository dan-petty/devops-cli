"""`devops k8s browser-check`: what the browser server must load and must not (#8050)."""

from __future__ import annotations

from typing import Annotated

import httpx2
import typer

from devops_cli.config.defaults import DEFAULT_BROWSER_CHECK_LOCAL_PORT
from devops_cli.dry_run import dry_run_class
from devops_cli.dry_run.requests import render_request_plan
from devops_cli.dry_run.state import is_dry_run, set_dry_run
from devops_cli.exceptions.k8s import ServiceProbeError
from devops_cli.k8s.browser_check import (
    HEALTH_PATH,
    NAMESPACE,
    SERVICE,
    SERVICE_PORT,
    CheckRow,
    plan_check,
    run_checks,
)
from devops_cli.k8s.service_probe import forward_service
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import TableColumn, TablePayload, print, print_success


def _print_rows(rows: list[CheckRow]) -> None:
    print(
        TablePayload(
            title=MESSAGES.k8s.table_title_browser_check,
            columns=[
                TableColumn(header="Check"),
                TableColumn(header="Target"),
                TableColumn(header="Result"),
                TableColumn(header="Verdict"),
            ],
            rows=[
                [row.check, row.target, row.result, "pass" if row.passed else "FAIL"]
                for row in rows
            ],
        )
    )


@dry_run_class("request-plan")
def k8s_browser_check(
    local_port: Annotated[
        int, typer.Option("--local-port", help=HELP.k8s.browser_check_local_port)
    ] = DEFAULT_BROWSER_CHECK_LOCAL_PORT,
    context: Annotated[str | None, typer.Option("--context", help=HELP.options.context)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Check the browser server through a local port-forward. It must load a public page. It must
    reach no internal address (the metadata address, the Kubernetes API and the roadmap Service).
    The script of a public page must not open a WebSocket to the server on loopback, and a page on
    loopback must open it, which shows that the probe works. Run it after each update of the
    Playwright release. Exits 1 when a check fails."""
    set_dry_run(dry_run)
    if dry_run or is_dry_run():
        render_request_plan(
            "devops k8s browser-check would make these calls:",
            plan_check(local_port, context),
            [MESSAGES.k8s.browser_check_dry_run],
        )
        return
    with forward_service(
        service=SERVICE,
        namespace=NAMESPACE,
        remote_port=SERVICE_PORT,
        local_port=local_port,
        health_path=HEALTH_PATH,
        context=context,
    ) as base_url:
        rows = list(run_checks(str(httpx2.URL(base_url).copy_with(scheme="ws"))))
    _print_rows(rows)
    if failed := [f"{row.check} {row.target}" for row in rows if not row.passed]:
        raise ServiceProbeError(
            MESSAGES.k8s.browser_check_failed.format(count=len(failed), detail="; ".join(failed))
        )
    print_success(MESSAGES.k8s.browser_check_passed.format(count=len(rows)))
