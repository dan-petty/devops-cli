"""`devops k8s browser-check`: what the browser server must load and must not (#8050, #8122)."""

from __future__ import annotations

from typing import Annotated

import typer

from devops_cli.commands.k8s.cluster_jobs import (
    DEFAULT_JOB_START_TIMEOUT_SECONDS,
    dry_run_job,
    execute_job,
)
from devops_cli.dry_run import PlannedRequest, dry_run_class, render_request_plan
from devops_cli.dry_run.state import is_dry_run, set_dry_run
from devops_cli.exceptions.k8s import ServiceProbeError
from devops_cli.k8s.browser_check import (
    BROWSER_CLIENT_LABEL,
    BROWSER_CLIENT_LABEL_VALUE,
    PROBE_POD_PREFIX,
    CheckRow,
    in_cluster_server,
    label_probe_labels,
    label_probe_target,
    plan_label_probe,
    run_checks,
)
from devops_cli.k8s.cluster_job import JOB_NAMESPACE
from devops_cli.k8s.context import resolve_context
from devops_cli.k8s.service_probe import probe_from_pod
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import TableColumn, TablePayload, print, print_success

# The args of the check Job's container: the same command in the pod of the cluster.
CHECK_ARGS = ("k8s", "browser-check", "--in-cluster")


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


def _check_server(server: str) -> None:
    """Run each check against the browser server at `server`, print the rows, and raise when one
    fails."""
    rows = list(run_checks(server))
    _print_rows(rows)
    if failed := [f"{row.check} {row.target}" for row in rows if not row.passed]:
        raise ServiceProbeError(
            MESSAGES.k8s.browser_check_failed.format(count=len(failed), detail="; ".join(failed))
        )
    print_success(MESSAGES.k8s.browser_check_passed.format(count=len(rows)))


def _plan(context: str | None) -> list[PlannedRequest]:
    """The calls of the check Job and of the label probe, in order, with a placeholder for each
    value that a read gives."""
    return [
        *dry_run_job(
            CHECK_ARGS,
            context,
            wait=True,
            start_timeout=DEFAULT_JOB_START_TIMEOUT_SECONDS,
            labels={BROWSER_CLIENT_LABEL: BROWSER_CLIENT_LABEL_VALUE},
        ).requests,
        *plan_label_probe(context),
    ]


def _check_from_cluster(context: str | None) -> None:
    """Run the checks in a Job of namespace devops, then try TCP 3000 of the browser Service from a
    pod of that namespace with no browser client label."""
    run = execute_job(
        CHECK_ARGS,
        context,
        wait=True,
        start_timeout=DEFAULT_JOB_START_TIMEOUT_SECONDS,
        labels={BROWSER_CLIENT_LABEL: BROWSER_CLIENT_LABEL_VALUE},
    )
    if run.exit_code:
        raise ServiceProbeError(
            MESSAGES.k8s.browser_check_job_failed.format(name=run.name, code=run.exit_code)
        )
    rows = probe_from_pod(
        namespace=JOB_NAMESPACE,
        labels=label_probe_labels(),
        targets=[label_probe_target()],
        name_prefix=PROBE_POD_PREFIX,
        context=context,
    )
    if opened := [row.role for row in rows if row.reached]:
        raise ServiceProbeError(
            MESSAGES.k8s.browser_check_label_probe_failed.format(
                label=BROWSER_CLIENT_LABEL,
                value=BROWSER_CLIENT_LABEL_VALUE,
                detail=", ".join(opened),
            )
        )
    print_success(MESSAGES.k8s.browser_check_cluster_passed.format(name=run.name))


@dry_run_class("request-plan")
def k8s_browser_check(
    in_cluster: Annotated[
        bool, typer.Option("--in-cluster", help=HELP.k8s.browser_check_in_cluster)
    ] = False,
    context: Annotated[str | None, typer.Option("--context", help=HELP.options.context)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Check the browser server in the cluster. The command runs the checks in a Job of namespace
    devops whose pod carries the label browser-client, because the port-forward of the browser pod
    fails under RuntimeClass gvisor. The server must load a public page. It must reach no internal
    address (the metadata address, the Kubernetes API and the roadmap Service). The script of a
    public page must not open a WebSocket to the server on loopback, and a page on loopback must
    open it, which shows that the probe works. The command then tries TCP 3000 of the browser
    Service from a pod with no browser-client label, and that connect must be refused, because the
    egress policies of namespace devops give the port to a pod with the label browser-client only.
    Run it after each update of the Playwright release. Exits 1 when a check fails."""
    set_dry_run(dry_run)
    # The Job and the label probe reach one cluster: the option, else the configured context.
    resolved = resolve_context(context)
    if dry_run or is_dry_run():
        render_request_plan(
            "devops k8s browser-check would make these calls:",
            _plan(resolved),
            [MESSAGES.k8s.browser_check_dry_run],
        )
        return
    if in_cluster:
        _check_server(in_cluster_server())
        return
    _check_from_cluster(resolved)
