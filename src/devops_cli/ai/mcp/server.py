"""FastMCP server implementation for devops-cli."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
from contextvars import ContextVar
from typing import Any, Final, Literal, Protocol

from fastmcp import Context, FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.exceptions import ValidationError as FastMCPValidationError
from fastmcp.server.middleware import Middleware
from fastmcp.server.transforms.visibility import get_visibility_rules
from fastmcp.tools import Tool
from key_value.aio.stores.memory import MemoryStore
from pydantic import ValidationError as PydanticValidationError

from devops_cli.ai.mcp.argument_contract import (
    ArgumentValueLogFilter,
    argument_refusal,
    pydantic_violations,
    schema_violations,
)
from devops_cli.ai.mcp.generator import generate_mcp_tools
from devops_cli.ai.schema_reflection import ArgumentViolation
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_EXIT_USAGE,
    CONST_FASTMCP_OPERATIONS_LOGGER,
    CONST_MCP_EAGER_DOMAINS,
    CONST_MCP_LAZY_DOMAINS,
    CONST_MCP_MAX_COMMAND_OUTPUT_CHARS,
    CONST_MCP_WITHHELD_TAG,
)
from devops_cli.config.defaults import (
    DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS,
    DEFAULT_MCP_SERVER_PORT,
    DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS,
    DEFAULT_MCP_TOOL_SHORT_TIMEOUT_SECONDS,
    DEFAULT_MCP_TOOL_TIMEOUT_SECONDS,
    DEFAULT_TRUNCATION_SUFFIX,
)
from devops_cli.exceptions import SecurityError, ValidationError
from devops_cli.lang import ERRORS, MESSAGES
from devops_cli.models.ai import MCPToolInfo
from devops_cli.telemetry.library_spans import install_library_spans

# The rules of each session's hydrated domains. The store is ours so that a test can empty it.
_SESSION_STATE = MemoryStore()
_SESSION_STATE_COLLECTION = "fastmcp_state"
# Holds an item once a session has hydrated a domain, until the next reset.
_hydrated_since_reset: set[str] = set()

# The most characters of a tool answer. A model reads the answer, so each server keeps the default.
# Only the brain endpoint sets another one, for the time of one call (`brain_endpoint`, #11720).
max_output_chars: Final[ContextVar[int]] = ContextVar(
    "mcp_max_output_chars", default=CONST_MCP_MAX_COMMAND_OUTPUT_CHARS
)

mcp = FastMCP(
    name="devops-cli",
    instructions=(
        "DevOps CLI Model Context Protocol Server. Provides tools for AI code reviews, "
        "repository automation, SSH key management, Kubernetes, ArgoCD, Grafana, "
        "Prometheus monitoring, Docker cleanup, and quality gates."
    ),
    session_state_store=_SESSION_STATE,
)


def _dump_compact_json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def _bound_json_list(items: list[Any], max_chars: int) -> str | None:
    empty = _dump_compact_json({"records": [], "_meta": {"dropped": len(items)}})
    if len(empty) > max_chars:
        return None
    lo, hi = 0, len(items)
    best = empty
    while lo <= hi:
        mid = (lo + hi) // 2
        candidate = _dump_compact_json(
            {"records": items[:mid], "_meta": {"dropped": len(items) - mid}}
        )
        if len(candidate) <= max_chars:
            best = candidate
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def _bound_json_object(obj: dict[str, Any], max_chars: int) -> str | None:
    list_keys = [key for key, value in obj.items() if isinstance(value, list)]
    if not list_keys:
        return None
    target_key = max(list_keys, key=lambda key: len(obj[key]))
    items: list[Any] = obj[target_key]
    empty = _dump_compact_json({**obj, target_key: [], "_meta": {"dropped": len(items)}})
    if len(empty) > max_chars:
        return None
    lo, hi = 0, len(items)
    best = empty
    while lo <= hi:
        mid = (lo + hi) // 2
        candidate = _dump_compact_json(
            {**obj, target_key: items[:mid], "_meta": {"dropped": len(items) - mid}}
        )
        if len(candidate) <= max_chars:
            best = candidate
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def _bound_text_lines(text: str, max_chars: int) -> str:
    budget = max_chars - len(DEFAULT_TRUNCATION_SUFFIX)
    if budget <= 0:
        return DEFAULT_TRUNCATION_SUFFIX
    kept: list[str] = []
    used = 0
    for line in text.splitlines():
        added = len(line) + (1 if kept else 0)
        if used + added > budget:
            break
        kept.append(line)
        used += added
    if not kept:
        return DEFAULT_TRUNCATION_SUFFIX
    return "\n".join(kept) + DEFAULT_TRUNCATION_SUFFIX


def _bound_output(text: str, max_chars: int = CONST_MCP_MAX_COMMAND_OUTPUT_CHARS) -> str:
    """Bound tool output length, keeping valid JSON on record boundaries or cutting at whole lines (#9766)."""
    if len(text) <= max_chars:
        return text
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, list):
        bounded = _bound_json_list(parsed, max_chars)
        if bounded is not None:
            return bounded
    elif isinstance(parsed, dict):
        bounded = _bound_json_object(parsed, max_chars)
        if bounded is not None:
            return bounded
    return _bound_text_lines(text, max_chars)


def _finalize_tool_output(text: str) -> str:
    """Mask secrets and bound text before returning it from any MCP text tool (#9766)."""
    from devops_cli.security.sanitizer import mask_secrets

    return _bound_output(mask_secrets(text.strip()), max_output_chars.get())


class FailedCallError(ToolError):
    """A tool call with no answer, and the exit code that tells why. The text is for the client. A
    middleware reads `exit_code`, because the text of a command can change (#11802)."""

    def __init__(self, text: str, exit_code: int) -> None:
        super().__init__(text)
        self.exit_code = exit_code


def _run_mcp_cmd(
    cmd: list[str],
    timeout: float = DEFAULT_MCP_TOOL_SHORT_TIMEOUT_SECONDS,
    env: dict[str, str] | None = None,
) -> str:
    """Run a `devops` command for an MCP tool through the dispatcher and return masked output."""
    from devops_cli.ai.mcp.dispatcher import get_mcp_dispatcher

    exit_code, output = get_mcp_dispatcher().dispatch(cmd, timeout=timeout, env=env)
    clean = _finalize_tool_output(output)
    if exit_code != 0:
        raise FailedCallError(f"Command exited with status {exit_code}:\n{clean}", exit_code)
    return clean or "Success"


def _validate_mcp_arg(name: str, value: str) -> None:
    """Reject MCP tool arguments that start with a hyphen to prevent flag injection."""
    if value.startswith("-"):
        raise ValidationError(
            ERRORS.mcp.hyphen_prefixed_argument.format(name=name),
            field=name,
        )


# ── Hand-Written Native Tools ───────────────────────────────────────────────────


@mcp.tool(annotations={"readOnlyHint": True}, tags={"k8s"})
def k8s_tempo_info() -> str:
    """Retrieve Tempo distributed tracing HTTP API URL and OTLP trace endpoints."""
    return _finalize_tool_output(
        "Tempo Tracing Endpoints:\n"
        "- HTTP API: http://localhost:3200\n"
        "- OTLP gRPC: localhost:4317\n"
        "- OTLP HTTP: http://localhost:4318/v1/traces"
    )


@mcp.tool(annotations={"readOnlyHint": True}, tags={"security"})
def security_intel_package(package_name: str, version: str = "", ecosystem: str = "PyPI") -> str:
    """Query the OSV.dev vulnerability database for package CVE intelligence."""
    _validate_mcp_arg("package_name", package_name)
    if version:
        _validate_mcp_arg("version", version)
    if ecosystem:
        _validate_mcp_arg("ecosystem", ecosystem)
    from devops_cli.ai.tools.builtin_tools import scan_osv

    return _finalize_tool_output(
        scan_osv(package_name=package_name, version=version, ecosystem=ecosystem)
    )


@mcp.tool(annotations={"readOnlyHint": True}, tags={"security"})
def security_intel_network(target: str) -> str:
    """Check IP or domain threat intelligence via Shodan and Cloudflare Radar."""
    _validate_mcp_arg("target", target)
    from devops_cli.ai.tools.builtin_tools import check_threat_intel

    return _finalize_tool_output(check_threat_intel(target=target))


@mcp.tool(annotations={"readOnlyHint": True}, tags={"scan"})
def scan_uv_audit(directory: str = ".") -> str:
    """Audit the packages that the uv.lock of a project pins, as it is, for known vulnerabilities and adverse project statuses, with uv audit."""
    _validate_mcp_arg("directory", directory)
    from devops_cli.ai.mcp.path_confinement import confine_tool_paths
    from devops_cli.ai.tools.builtin_tools import scan_uv_audit as _native_uv_audit

    confine_tool_paths("scan_uv_audit", {"directory": directory})
    return _finalize_tool_output(_native_uv_audit(directory=directory))


# ── FastMCP Dynamic System State Resources ─────────────────────────────────────


def _run_mcp_resource(
    resource_uri: str,
    cmd: list[str],
    timeout: float = DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS,
) -> str:
    """Run the command of a resource in a child process and stream the state update to subscribers."""
    output = _run_mcp_cmd(cmd, timeout=timeout)
    from devops_cli.ai.mcp.dispatcher import get_mcp_dispatcher

    get_mcp_dispatcher().subscriptions.notify(resource_uri, output)
    return output


@mcp.resource("resource://workspace/status")
def get_workspace_resource() -> str:
    """Return live workspace inventory and repository statuses."""
    return _run_mcp_resource(
        "resource://workspace/status",
        ["uv", "run", "devops", "repos", "list"],
        timeout=DEFAULT_MCP_TOOL_SHORT_TIMEOUT_SECONDS,
    )


@mcp.resource("resource://config/active")
def get_config_resource() -> str:
    """Return active configuration settings."""
    return _run_mcp_resource(
        "resource://config/active",
        ["uv", "run", "devops", "config", "show"],
        timeout=DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS,
    )


@mcp.resource("resource://telemetry/status")
def get_telemetry_resource() -> str:
    """Return OpenTelemetry distributed tracing and Prometheus metrics status."""
    return _run_mcp_cmd(
        ["uv", "run", "devops", "telemetry", "status"],
        timeout=DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS,
    )


@mcp.resource("resource://telemetry/logfire")
def get_logfire_resource() -> str:
    """Return Logfire structured AI observability status and token metrics."""
    return _run_mcp_cmd(
        ["uv", "run", "devops", "telemetry", "logfire", "--json"],
        timeout=DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS,
    )


# Each `resource://gh/` resource waits longer than a GitHub session read
# (`DEFAULT_GH_SESSION_READ_TIMEOUT_SECONDS`), so a read that gets no answer fails first and the
# resource returns its error, not the timeout of the dispatch (#4678).
@mcp.resource("resource://gh/pages/status")
def get_gh_pages_resource() -> str:
    """Return live GitHub Pages publishing status, build type, and custom domain."""
    return _run_mcp_cmd(
        ["uv", "run", "devops", "gh", "pages", "status"],
        timeout=DEFAULT_MCP_TOOL_TIMEOUT_SECONDS,
    )


@mcp.resource("resource://gh/issue/triage")
def get_gh_issue_resource() -> str:
    """Return taxonomy triage audit and aggregated open GitHub issue counts by label."""
    return _run_mcp_cmd(
        ["uv", "run", "devops", "gh", "issue", "triage"],
        timeout=DEFAULT_MCP_TOOL_TIMEOUT_SECONDS,
    )


@mcp.resource("resource://argo/fleet/status")
def get_argo_fleet_status_resource() -> str:
    """Return live ArgoCD multi-cluster fleet synchronization status across all managed clusters."""
    return _run_mcp_cmd(
        ["uv", "run", "devops", "argo", "cd", "applications", "list"],
        timeout=DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS,
    )


@mcp.resource("resource://ai/gateway")
def get_ai_gateway_resource() -> str:
    """Return live LLM Gateway health and active virtual model routing table."""
    return _run_mcp_cmd(
        ["uv", "run", "devops", "ai", "gateway", "status", "--format", "json"],
        timeout=DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS,
    )


@mcp.resource("resource://ai/spend")
def get_ai_spend_resource() -> str:
    """Return lifetime AI spend report aggregated by backend server in JSON format."""
    return _run_mcp_cmd(
        ["uv", "run", "devops", "ai", "cost", "report", "--by", "server", "--format", "json"],
        timeout=DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS,
    )


@mcp.resource("resource://ai/constellation")
def get_ai_constellation_resource() -> str:
    """Return the constellation flag: state, reason and recorded fallback route."""
    return _run_mcp_cmd(
        ["uv", "run", "devops", "ai", "constellation", "--format", "json"],
        timeout=DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS,
    )


@mcp.resource("resource://vault/status")
def get_vault_resource() -> str:
    """Return live HashiCorp Vault cluster health, sealing, and initialization status."""
    return _run_mcp_cmd(
        ["uv", "run", "devops", "vault", "health"],
        timeout=DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS,
    )


@mcp.resource("resource://valkey/status")
def get_valkey_resource() -> str:
    """Return live Valkey caching server status, memory usage, and health."""
    return _run_mcp_cmd(
        ["uv", "run", "devops", "valkey", "stats"],
        timeout=DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS,
    )


@mcp.resource("resource://sandbox/instances")
def get_sandbox_instances_resource() -> str:
    """Return live inventory of registered and active sandbox container instances."""
    return _run_mcp_cmd(
        ["uv", "run", "devops", "sandbox", "status", "--all", "--json"],
        timeout=DEFAULT_MCP_TOOL_FAST_TIMEOUT_SECONDS,
    )


@mcp.resource("resource://mcp/tools")
def get_mcp_catalog_resource() -> str:
    """Return live catalog of registered FastMCP tools and descriptions."""
    tools = list_mcp_tools()
    return "\n".join(f"- {t.name}: {t.description}" for t in tools)


# ── FastMCP Prompts ─────────────────────────────────────────────────────────────

_SECURITY_AUDIT_PROMPT_TEMPLATE = load_task_prompt("security_audit_prompt.md")
_K8S_DIAGNOSTICS_PROMPT_TEMPLATE = load_task_prompt("k8s_diagnostics_prompt.md")
_ARCHITECTURE_ANALYSIS_PROMPT_TEMPLATE = load_task_prompt("architecture_analysis_prompt.md")


@mcp.prompt()
def security_audit_prompt(target: str = ".") -> str:
    """Prompt template for running a multi-layer security audit across dependencies and code."""
    return _SECURITY_AUDIT_PROMPT_TEMPLATE.format(target=target)


@mcp.prompt()
def k8s_diagnostics_prompt(namespace: str = "default") -> str:
    """Prompt template for diagnosing Kubernetes cluster, workload, and pod health."""
    return _K8S_DIAGNOSTICS_PROMPT_TEMPLATE.format(namespace=namespace)


@mcp.prompt()
def architecture_analysis_prompt(target: str = "src") -> str:
    """Prompt template for analyzing software architecture, modularity, and dependencies."""
    return _ARCHITECTURE_ANALYSIS_PROMPT_TEMPLATE.format(target=target)


def _tool_read_only_hint(tool: Any) -> bool | None:
    """Extract the read_only_hint boolean from a FastMCP tool's annotations."""
    annotations = getattr(tool, "annotations", None)
    raw = getattr(annotations, "read_only_hint", None) if annotations is not None else None
    return raw if isinstance(raw, bool) else None


def list_mcp_tools() -> list[MCPToolInfo]:
    """Return every tool registered on the FastMCP server, gated or not.

    This documents the catalogue -- it drives `devops ai mcp export-schemas` and
    `docs/MCP_TOOLS.md` -- so it reads the registry rather than the client-facing listing.
    `mcp.list_tools()` applies the visibility rules and would report only what a client is offered
    before hydrating, which would silently shrink the published reference to a quarter.
    """
    tools = asyncio.run(mcp._list_tools())
    return [
        MCPToolInfo(
            name=t.name,
            description=t.description or MESSAGES.mcp.no_description_provided,
            read_only_hint=_tool_read_only_hint(t),
        )
        for t in tools
    ]


_REMOTE_TRANSPORT_LABELS: dict[str, str] = {"sse": "SSE", "streamable-http": "streamable HTTP"}


def check_bind(transport: str, host: str, *, allow_remote: bool = False) -> None:
    """Refuse a network transport (`sse`, `streamable-http`) on a host that is not loopback,
    unless `allow_remote` is set. The server start and its dry run both call it."""
    from devops_cli.core.validation import is_loopback_host

    label = _REMOTE_TRANSPORT_LABELS.get(transport)
    if label is not None and not allow_remote and not is_loopback_host(host):
        raise SecurityError(ERRORS.mcp.security_non_loopback.format(transport=label, host=host))


def transport_token(transport: str, role: str | None = None) -> str | None:
    """The bearer token that `streamable-http` needs. It raises `SecurityError` when the token
    is missing or too short, so the transport never starts open. The other transports return
    None. The server start and its dry run both call it."""
    if transport != "streamable-http":
        return None
    from devops_cli.ai.mcp.remote import resolve_token

    return resolve_token(role)


class FastMCPRunner(Protocol):
    """Seam that starts the stdio and SSE FastMCP transports (#9787)."""

    def run(
        self, transport: Literal["stdio", "http", "sse", "streamable-http"], **options: Any
    ) -> None: ...


class RealFastMCPRunner:
    """Default FastMCP runner delegating directly to `mcp.run`."""

    def run(
        self, transport: Literal["stdio", "http", "sse", "streamable-http"], **options: Any
    ) -> None:
        mcp.run(transport=transport, **options)


_FASTMCP_RUNNER: FastMCPRunner | None = None
_FASTMCP_RUNNER_LOCK = threading.Lock()


def get_fastmcp_runner() -> FastMCPRunner:
    """Return the installed FastMCP runner, or `RealFastMCPRunner` when none is installed."""
    with _FASTMCP_RUNNER_LOCK:
        return _FASTMCP_RUNNER if _FASTMCP_RUNNER is not None else RealFastMCPRunner()


def install_fastmcp_runner(runner: FastMCPRunner) -> None:
    """Install a custom `FastMCPRunner` for stdio and SSE starts until `remove_fastmcp_runner`."""
    global _FASTMCP_RUNNER
    with _FASTMCP_RUNNER_LOCK:
        _FASTMCP_RUNNER = runner


def remove_fastmcp_runner() -> None:
    """Remove any installed `FastMCPRunner`, restoring `RealFastMCPRunner`."""
    global _FASTMCP_RUNNER
    with _FASTMCP_RUNNER_LOCK:
        _FASTMCP_RUNNER = None


def run_mcp_server(
    transport: str = "stdio",
    host: str = "127.0.0.1",
    port: int = DEFAULT_MCP_SERVER_PORT,
    allow_remote: bool = False,
    role: str | None = None,
) -> None:
    """Launch the FastMCP server using the stdio, sse or streamable-http transport. `role` is the
    brain role of the brain endpoint, or none for the job roles (`streamable-http` only)."""
    check_bind(transport, host, allow_remote=allow_remote)
    token = transport_token(transport, role)
    # FastMCP opens its `tools/call <tool>` span through the OpenTelemetry API, which records
    # nothing until the process sets an SDK provider. One install covers every transport (#9218).
    install_library_spans()
    if token is not None:
        from devops_cli.ai.mcp.dispatcher import SubprocessDispatcher, install_mcp_dispatcher
        from devops_cli.ai.mcp.remote import serve_streamable_http

        # The role endpoints run two tool commands at the same time, so one slow call does not
        # hold back the other clients (#9765). The stdio server keeps one slot.
        install_mcp_dispatcher(
            SubprocessDispatcher(max_commands=DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS)
        )
        serve_streamable_http(host, port, token, role)
    elif transport == "sse":
        get_fastmcp_runner().run(transport="sse", host=host, port=port)
    else:
        get_fastmcp_runner().run(transport="stdio", show_banner=False)


# =============================================================================
# Lazy domain-gated tool hydration
# =============================================================================

# A lazy domain's tools carry the domain as a tag, and one global rule hides them. A hydration
# enables the tag for the calling session only, so FastMCP keeps the rules of each client, sends
# `notifications/tools/list_changed` with the request that caused it, and refuses a call to a tool
# that the session has not enabled (#8509). Filtering never removes a tool from the server: the
# schema exporter and the role servers read the whole catalogue with `mcp._list_tools()`, and
# the in-process bridge reads the registered tools of the local provider.


def _refused_arguments(tool: Tool, violations: list[ArgumentViolation]) -> FailedCallError:
    """The error of a call whose arguments the contract of `tool` refuses. No command ran, and the
    exit code is the one that the CLI gives for a wrong argument."""
    text = argument_refusal(tool.name, tool.parameters, violations)
    return FailedCallError(text, CONST_EXIT_USAGE)


class ArgumentContractMiddleware(Middleware):
    """Refuse a call its tool's published schema does not allow, before the handler runs.

    FastMCP validates arguments with pydantic in lax mode, so `{"number": true, "post": true}`
    ran `review_pr` against PR 1 and commented on it. The SDK's strict check is no substitute:
    it sees only listed tools, and it quotes the value. This resolves the tool that the session
    can call, and refuses `1.0` for any integer,
    though JSON Schema counts it as one. Pydantic still runs afterwards, and its refusal is
    answered with the same envelope.

    A role server of the HTTP transport passes itself, so the check reads its tools and not the
    whole catalogue.
    """

    def __init__(self, server: FastMCP | None = None) -> None:
        self._server = server

    async def on_call_tool(self, context: Any, call_next: Any) -> Any:
        tool = await (self._server or mcp).get_tool(context.message.name)
        if tool is None:
            return await call_next(context)
        violations = schema_violations(tool.parameters, context.message.arguments or {})
        if violations:
            raise _refused_arguments(tool, violations)
        try:
            return await call_next(context)
        except FastMCPValidationError as exc:
            if not isinstance(exc.__cause__, PydanticValidationError):
                raise
            violations = pydantic_violations(tool.parameters, exc.__cause__)
            raise _refused_arguments(tool, violations) from None


def reset_hydrated_domains() -> None:
    """Forget the hydrated domains of every session, restoring the eager-only listing.

    It does nothing when no session hydrated a domain since the last reset, so a test that never
    hydrates opens no event loop here. The coroutine runs on a loop of its own that is never made
    the current loop. `asyncio.run` would reset the current loop of the thread, which another
    caller may hold.
    """
    if not _hydrated_since_reset:
        return
    _hydrated_since_reset.clear()
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(_empty_session_state())
    finally:
        loop.close()


async def _empty_session_state() -> None:
    keys = await _SESSION_STATE.keys(collection=_SESSION_STATE_COLLECTION)
    await _SESSION_STATE.delete_many(keys=keys, collection=_SESSION_STATE_COLLECTION)


@mcp.tool(annotations={"readOnlyHint": True})
async def hydrate_tool_domain(domain: str, ctx: Context) -> dict[str, Any]:
    """Advertise the tools for one domain, which are withheld from the listing by default.

    Call this before you list or call a tool of a domain: a tool of a domain that the session did
    not hydrate is unknown to it. Available lazy domains include `argo`,
    `benchmark`, `brain`, `branches`, `docker`, `docs`, `gh`, `grafana`, `k8s`, `pr`,
    `prometheus`, `rag`, `repos`, `research`, `roadmap`, `sandbox`, `scan`, `security`, `ssh`,
    `telemetry`, `tf`, `tls`, `valkey`, `vault` and `verify`.
    Pass the domain name alone, for example `k8s`.
    """
    key = domain.strip().lower().removesuffix("_")
    if not key or not re.fullmatch(r"^[a-z0-9_-]{1,64}$", key):
        return {
            "domain": key[:64] if key else "",
            "hydrated": False,
            "detail": "invalid domain name",
        }
    if key in CONST_MCP_EAGER_DOMAINS:
        return {"domain": key, "hydrated": False, "detail": "always advertised"}
    if key not in CONST_MCP_LAZY_DOMAINS:
        return {"domain": key, "hydrated": False, "detail": f"unknown domain: {key}"}
    await ctx.enable_components(tags={key}, components={"tool"})
    _hydrated_since_reset.add(key)
    return {
        "domain": key,
        "hydrated": True,
        "advertised_domains": sorted(await _hydrated_domains(ctx)),
    }


async def _hydrated_domains(ctx: Context) -> set[str]:
    """Return the domains that the session of `ctx` has enabled."""
    return {
        tag
        for rule in await get_visibility_rules(ctx)
        if rule["enabled"]
        for tag in rule.get("tags") or ()
    }


mcp.add_middleware(ArgumentContractMiddleware())
logging.getLogger(CONST_FASTMCP_OPERATIONS_LOGGER).addFilter(ArgumentValueLogFilter())

# ── Dynamic Tool Generation From Typer App ─────────────────────────────────────

_GENERATED_TOOLS = generate_mcp_tools(mcp)
mcp.disable(tags=set(CONST_MCP_LAZY_DOMAINS) | {CONST_MCP_WITHHELD_TAG}, components={"tool"})
globals().update(_GENERATED_TOOLS)
