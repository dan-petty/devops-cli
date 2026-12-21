"""Cluster probe and RBAC checks for Deployment `mcp-server` (#7348)."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from devops_cli.config.defaults import DEFAULT_K8S_NAMESPACE
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.k8s import ServiceProbeError
from devops_cli.k8s.service_probe import forward_argv, forward_service
from devops_cli.roadmap.tools import HOLDER_BRAIN, tool_names

NAMESPACE: Final = "devops"
SERVICE: Final = "mcp-server"
SERVICE_ACCOUNT: Final = "mcp-server"
SERVICE_PORT: Final = 8001
HEALTH_PATH: Final = "/healthz"
PLANNING_MCP_PATH: Final = "/planning/mcp"
# The brain endpoint (#9693): Service `brain-mcp` serves the role brain at `/brain/mcp`, and the
# check lists its tools. The expected names are the ones of the registry, so no second list drifts.
BRAIN_SERVICE: Final = "brain-mcp"
BRAIN_MCP_PATH: Final = "/brain/mcp"
CHECKED_TOOLS: Final[tuple[str, ...]] = (
    "k8s_status",
    "k8s_pods",
    "argo_cd_applications_list",
    "grafana_dashboards_list",
    "prometheus_query",
)
# The arguments of each checked tool that needs one. `vector(1)` reads no series, so its answer is
# the same on each cluster (#9732).
TOOL_ARGUMENTS: Final[dict[str, dict[str, Any]]] = {
    "k8s_pods": {"namespace": DEFAULT_K8S_NAMESPACE},
    "prometheus_query": {"expr": "vector(1)"},
}

_FORBIDDEN_RE: Final = re.compile(r'cannot\s+([a-z]+)\s+resource\s+"([^"]+)"', re.IGNORECASE)
_ERROR_MARKERS: Final[tuple[str, ...]] = (
    "not configured",
    "is not available",
    "failed to query",
    "command exited with status",
    "forbidden:",
    "error:",
    "run: devops config set",
)


@dataclass(frozen=True)
class ToolCheckRow:
    """Result of probing one MCP tool."""

    tool: str
    ok: bool
    detail: str
    forbidden: tuple[str, str] | None = None


@dataclass(frozen=True)
class McpServerCheckReport:
    """Complete result of tool probes and read-only RBAC checks for `mcp-server`."""

    tool_rows: tuple[ToolCheckRow, ...]
    rbac_problems: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return all(row.ok for row in self.tool_rows) and not self.rbac_problems


def parse_forbidden_permission(text: str) -> tuple[str, str] | None:
    """Extract `(verb, resource)` from a Kubernetes Forbidden error string, if present."""
    match = _FORBIDDEN_RE.search(text)
    if match is None:
        return None
    return match.group(1).lower(), match.group(2)


def is_tool_error(text: str) -> bool:
    """Return whether an MCP tool response indicates a settings, RBAC, or command failure."""
    stripped = text.strip()
    if not stripped:
        return True
    lowered = stripped.lower()
    if parse_forbidden_permission(stripped) is not None:
        return True
    return any(marker in lowered for marker in _ERROR_MARKERS)


def plan_check(local_port: int, *, context: str | None = None) -> list[PlannedRequest]:
    """Return the planned requests for `devops k8s mcp-server-check --dry-run`."""
    base_url = f"http://127.0.0.1:{local_port}"
    requests = [
        PlannedRequest(
            method="EXEC",
            target=f"svc/{SERVICE} ({NAMESPACE})",
            argv=tuple(forward_argv(SERVICE, NAMESPACE, SERVICE_PORT, local_port, context=context)),
        ),
        PlannedRequest(method="GET", target=f"{base_url}{HEALTH_PATH}"),
    ]
    for tool_name in CHECKED_TOOLS:
        requests.append(
            PlannedRequest(
                method="POST",
                target=f"{base_url}{PLANNING_MCP_PATH}",
                stdin=tool_name,
            )
        )
    requests.append(
        PlannedRequest(
            method="POST",
            target=f"SubjectAccessReview (system:serviceaccount:{NAMESPACE}:{SERVICE_ACCOUNT} delete pods in {NAMESPACE})",
        )
    )
    requests.append(
        PlannedRequest(
            method="POST",
            target=f"SubjectAccessReview (system:serviceaccount:{NAMESPACE}:{SERVICE_ACCOUNT} get pods/log in {NAMESPACE})",
        )
    )
    return requests


@dataclass(frozen=True)
class BrainCheckReport:
    """The tools of the brain endpoint that the listing lacks, and the error of a listing that
    failed."""

    missing: tuple[str, ...]
    error: str = ""

    @property
    def passed(self) -> bool:
        return not self.missing and not self.error


def plan_brain_check(local_port: int, *, context: str | None = None) -> list[PlannedRequest]:
    """The planned requests for `devops k8s mcp-server-check --target brain --dry-run`."""
    base_url = f"http://127.0.0.1:{local_port}"
    return [
        PlannedRequest(
            method="EXEC",
            target=f"svc/{BRAIN_SERVICE} ({NAMESPACE})",
            argv=tuple(
                forward_argv(BRAIN_SERVICE, NAMESPACE, SERVICE_PORT, local_port, context=context)
            ),
        ),
        PlannedRequest(method="GET", target=f"{base_url}{HEALTH_PATH}"),
        PlannedRequest(method="POST", target=f"{base_url}{BRAIN_MCP_PATH}", stdin="tools/list"),
    ]


def run_brain_check(list_tools: Callable[[], list[str]]) -> BrainCheckReport:
    """List the tools of the brain endpoint and report each expected tool that is absent."""
    try:
        listed = set(list_tools())
    except (DevOpsCLIError, OSError, RuntimeError, ValueError) as exc:
        return BrainCheckReport(missing=(), error=f"Error: {exc}")
    return BrainCheckReport(
        missing=tuple(name for name in tool_names(HOLDER_BRAIN) if name not in listed)
    )


def open_brain_tool_lister(
    *,
    local_port: int,
    token: str,
    context: str | None,
    timeout_seconds: float,
) -> Callable[[], list[str]]:
    """A synchronous lister of the tool names of `svc/brain-mcp` `/brain/mcp`, over a port-forward.
    It sends the brain token as the bearer token and calls no tool."""
    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport
    from fastmcp.exceptions import FastMCPError

    def list_tools() -> list[str]:
        with forward_service(
            service=BRAIN_SERVICE,
            namespace=NAMESPACE,
            remote_port=SERVICE_PORT,
            local_port=local_port,
            health_path=HEALTH_PATH,
            context=context,
        ) as base_url:
            transport = StreamableHttpTransport(
                url=f"{base_url}{BRAIN_MCP_PATH}",
                headers={"Authorization": f"Bearer {token}"},
            )

            async def _list() -> list[str]:
                try:
                    async with Client(transport, timeout=timeout_seconds) as client:
                        return [tool.name for tool in await client.list_tools()]
                except FastMCPError as exc:
                    raise ServiceProbeError(str(exc)) from exc

            return asyncio.run(_list())

    return list_tools


def _extract_mcp_text(result: Any) -> str:
    content = getattr(result, "content", None)
    if isinstance(content, list):
        parts = [str(getattr(item, "text", item)) for item in content]
        return "\n".join(parts).strip()
    return str(result).strip()


def open_planning_tool_caller(
    *,
    local_port: int,
    token: str,
    context: str | None,
    timeout_seconds: float,
) -> Callable[[str], str]:
    """Return a synchronous tool caller over a port-forward to `svc/mcp-server` `/planning/mcp`."""
    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport
    from fastmcp.exceptions import FastMCPError

    def call_tool(tool_name: str) -> str:
        args = dict(TOOL_ARGUMENTS.get(tool_name, {}))
        with forward_service(
            service=SERVICE,
            namespace=NAMESPACE,
            remote_port=SERVICE_PORT,
            local_port=local_port,
            health_path=HEALTH_PATH,
            context=context,
        ) as base_url:
            transport = StreamableHttpTransport(
                url=f"{base_url}{PLANNING_MCP_PATH}",
                headers={"Authorization": f"Bearer {token}"},
            )

            async def _invoke() -> str:
                try:
                    async with Client(transport, timeout=timeout_seconds) as client:
                        result = await client.call_tool(tool_name, args, raise_on_error=False)
                except FastMCPError as exc:
                    raise ServiceProbeError(str(exc)) from exc
                text = _extract_mcp_text(result)
                if getattr(result, "is_error", False) and not is_tool_error(text):
                    return f"Error: {text}"
                return text

            return asyncio.run(_invoke())

    return call_tool


def _allowed(
    auth_client: Any,
    *,
    namespace: str,
    service_account: str,
    verb: str,
    subresource: str | None = None,
) -> bool:
    """Whether a SubjectAccessReview allows `verb` on `pods` (or one of its subresources)."""
    from kubernetes import client as k8s_client

    review = k8s_client.V1SubjectAccessReview(
        api_version="authorization.k8s.io/v1",
        kind="SubjectAccessReview",
        spec=k8s_client.V1SubjectAccessReviewSpec(
            user=f"system:serviceaccount:{namespace}:{service_account}",
            resource_attributes=k8s_client.V1ResourceAttributes(
                namespace=namespace,
                verb=verb,
                resource="pods",
                subresource=subresource,
            ),
        ),
    )
    response = auth_client.create_subject_access_review(body=review)
    status = getattr(response, "status", None)
    return bool(getattr(status, "allowed", False))


def check_service_account_readonly(
    auth_client: Any,
    *,
    namespace: str = NAMESPACE,
    service_account: str = SERVICE_ACCOUNT,
) -> list[str]:
    """Verify the ServiceAccount cannot `delete` `pods` in `namespace`."""
    if _allowed(auth_client, namespace=namespace, service_account=service_account, verb="delete"):
        return [
            f"ServiceAccount system:serviceaccount:{namespace}:{service_account} "
            f"is allowed to delete pods in namespace '{namespace}'."
        ]
    return []


def check_service_account_reads_pod_logs(
    auth_client: Any,
    *,
    namespace: str = NAMESPACE,
    service_account: str = SERVICE_ACCOUNT,
) -> list[str]:
    """Verify the ServiceAccount can `get` `pods/log`, which the tool `k8s_logs` reads (#9732).

    The check asks the API server and does not call the tool: a line of a pod log is free text,
    and a line that holds `error:` would fail the tool row with no fault of the server.
    """
    if _allowed(
        auth_client,
        namespace=namespace,
        service_account=service_account,
        verb="get",
        subresource="log",
    ):
        return []
    return [
        f"ServiceAccount system:serviceaccount:{namespace}:{service_account} "
        f"cannot get pods/log in namespace '{namespace}', so the tool k8s_logs gets HTTP 403."
    ]


def run_mcp_server_check(
    *,
    call_tool: Callable[[str], str],
    auth_client: Any,
    namespace: str = NAMESPACE,
    service_account: str = SERVICE_ACCOUNT,
) -> McpServerCheckReport:
    """Call each planning cluster tool and verify read-only ServiceAccount RBAC."""
    rows: list[ToolCheckRow] = []
    for tool_name in CHECKED_TOOLS:
        try:
            output = call_tool(tool_name)
        except (DevOpsCLIError, OSError, RuntimeError, ValueError) as exc:
            rows.append(ToolCheckRow(tool=tool_name, ok=False, detail=f"Error: {exc}"))
            continue
        forbidden = parse_forbidden_permission(output)
        ok = not is_tool_error(output)
        rows.append(
            ToolCheckRow(
                tool=tool_name,
                ok=ok,
                detail=output.strip(),
                forbidden=forbidden,
            )
        )

    rbac_problems = (
        *check_service_account_readonly(
            auth_client, namespace=namespace, service_account=service_account
        ),
        *check_service_account_reads_pod_logs(
            auth_client, namespace=namespace, service_account=service_account
        ),
    )
    return McpServerCheckReport(tool_rows=tuple(rows), rbac_problems=rbac_problems)


__all__ = [
    "BRAIN_MCP_PATH",
    "BRAIN_SERVICE",
    "CHECKED_TOOLS",
    "TOOL_ARGUMENTS",
    "BrainCheckReport",
    "McpServerCheckReport",
    "ToolCheckRow",
    "check_service_account_readonly",
    "check_service_account_reads_pod_logs",
    "is_tool_error",
    "open_brain_tool_lister",
    "open_planning_tool_caller",
    "parse_forbidden_permission",
    "plan_brain_check",
    "plan_check",
    "run_brain_check",
    "run_mcp_server_check",
]
