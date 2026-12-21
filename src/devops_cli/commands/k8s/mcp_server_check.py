"""`devops k8s mcp-server-check`: verify cluster tool settings and RBAC for `mcp-server` (#7348)."""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import Annotated, Any

import typer

from devops_cli.config.defaults import (
    DEFAULT_MCP_SERVER_CHECK_LOCAL_PORT,
    DEFAULT_MCP_SERVER_CHECK_TIMEOUT_SECONDS,
)
from devops_cli.config.settings import get_mcp_token, get_roadmap_brain_token, load_settings
from devops_cli.dry_run import dry_run_class
from devops_cli.dry_run.requests import render_request_plan
from devops_cli.dry_run.state import is_dry_run, set_dry_run
from devops_cli.exceptions.k8s import KubernetesContextError
from devops_cli.k8s.api import KubernetesClientSource
from devops_cli.k8s.mcp_server_check import (
    McpServerCheckReport,
    open_brain_tool_lister,
    open_planning_tool_caller,
    plan_brain_check,
    plan_check,
    run_brain_check,
    run_mcp_server_check,
)
from devops_cli.lang import HELP
from devops_cli.output import print, print_error, print_success


class CheckTarget(StrEnum):
    """The endpoint that the check probes: the planning role of `mcp-server`, or the brain role
    of `brain-mcp` (#9693)."""

    PLANNING = "planning"
    BRAIN = "brain"


def _authorization_client(context: str | None) -> Any:
    """Build a Kubernetes AuthorizationV1Api client for `context`."""
    from kubernetes import client as k8s_client

    apis = KubernetesClientSource().connect(context)
    return k8s_client.AuthorizationV1Api(k8s_client.ApiClient(apis.configuration))


def _call_mcp_tool_session(
    context: str | None, *, local_port: int = DEFAULT_MCP_SERVER_CHECK_LOCAL_PORT
) -> Callable[[str], str]:
    """Return a caller that invokes MCP tools on `svc/mcp-server` `/planning/mcp`."""
    token = get_mcp_token(load_settings())
    if not token or not token.strip():
        raise KubernetesContextError("MCP bearer token (mcp.token) is not configured.")
    return open_planning_tool_caller(
        local_port=local_port,
        token=token.strip(),
        context=context,
        timeout_seconds=DEFAULT_MCP_SERVER_CHECK_TIMEOUT_SECONDS,
    )


def _list_brain_tools(
    context: str | None, *, local_port: int = DEFAULT_MCP_SERVER_CHECK_LOCAL_PORT
) -> Callable[[], list[str]]:
    """Return a lister of the tools of `svc/brain-mcp` `/brain/mcp`. It sends the brain token and
    never `mcp.token`."""
    token = get_roadmap_brain_token(load_settings())
    if not token or not token.strip():
        raise KubernetesContextError("Brain bearer token (roadmap.brain.token) is not configured.")
    return open_brain_tool_lister(
        local_port=local_port,
        token=token.strip(),
        context=context,
        timeout_seconds=DEFAULT_MCP_SERVER_CHECK_TIMEOUT_SECONDS,
    )


def _check_brain(context: str | None, local_port: int) -> None:
    """Probe `/brain/mcp` and exit 1 unless the 7 brain tools are listed."""
    try:
        list_tools = _list_brain_tools(context, local_port=local_port)
    except Exception as exc:
        print_error(str(exc), prefix=False)
        raise typer.Exit(1) from exc
    report = run_brain_check(list_tools)
    if report.error:
        print_error(report.error, prefix=False)
    for name in report.missing:
        print_error(f"{name}: missing from /brain/mcp", prefix=False)
    if not report.passed:
        raise typer.Exit(1)
    print_success("brain-mcp lists the brain tools.")


def _render_report(report: McpServerCheckReport) -> None:
    for row in report.tool_rows:
        status = "ok" if row.ok else "FAILED"
        summary = row.detail.splitlines()[0] if row.detail else ""
        print(f"{row.tool}: {status} - {summary}")
        if not row.ok and row.detail != summary:
            print(row.detail)
        if row.forbidden is not None:
            verb, resource = row.forbidden
            print_error(
                f"{row.tool}: permission denied (verb={verb}, resource={resource})",
                prefix=False,
            )
    for problem in report.rbac_problems:
        print_error(problem, prefix=False)


@dry_run_class("request-plan")
def k8s_mcp_server_check(
    context: Annotated[
        str | None,
        typer.Option("--context", "-c", help=HELP.options.context),
    ] = None,
    local_port: Annotated[
        int,
        typer.Option("--local-port", min=1, max=65535, help=HELP.k8s.mcp_server_check_local_port),
    ] = DEFAULT_MCP_SERVER_CHECK_LOCAL_PORT,
    target: Annotated[
        CheckTarget,
        typer.Option("--target", help=HELP.k8s.mcp_server_check_target),
    ] = CheckTarget.PLANNING,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Verify `mcp-server` planning tools return cluster data and hold read-only RBAC, or with
    `--target brain` verify that `brain-mcp` lists the brain tools."""
    if dry_run:
        set_dry_run(True)
    if is_dry_run():
        plan = (
            plan_brain_check(local_port, context=context)
            if target is CheckTarget.BRAIN
            else plan_check(local_port, context=context)
        )
        render_request_plan("devops k8s mcp-server-check would make these calls:", plan)
        return
    if target is CheckTarget.BRAIN:
        _check_brain(context, local_port)
        return

    try:
        call_tool = _call_mcp_tool_session(context)
        auth_client = _authorization_client(context)
    except Exception as exc:
        print_error(str(exc), prefix=False)
        raise typer.Exit(1) from exc

    report = run_mcp_server_check(call_tool=call_tool, auth_client=auth_client)
    _render_report(report)
    if not report.passed:
        raise typer.Exit(1)

    print_success("mcp-server cluster tool settings and read-only RBAC verified.")
