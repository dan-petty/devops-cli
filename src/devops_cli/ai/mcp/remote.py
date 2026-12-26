"""The MCP server on the network: one endpoint for each job role, behind one bearer token.

Every role has its own `FastMCP` server that holds only the tools of the role (`roles.py`), and
the HTTP app mounts the servers at `/<role>/mcp`. So the role of a connection is the path that
it called, which the deployment chooses, and nothing the model sends. A tool that a role does not
hold does not exist on its server, so a call by name fails there. The servers share no state:
they have no domain visibility rule and no `hydrate_tool_domain`, so the hydrated domains that the
stdio server keeps for each session are never read (#3219).

A role endpoint publishes each tool in the form that a chat client can use in the pod (#9741,
#9767). The description of a tool is the purpose of its entry in `src/devops_cli/roadmap/tools.py`.
The endpoint leaves out the options that give a chat client no data (`_LEFT_OUT_OPTIONS`) and the
LogQL mode of `k8s_logs`, which needs a service that the pod cannot reach. The pod has no git
checkout, so `repo` is required. The stdio server keeps the full tools.

The server checks the bearer token before any tool runs, with a constant-time comparison, and
refuses to start without one. The `ops` role has no endpoint.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Any, Final

from fastapi import FastAPI
from fastmcp import FastMCP
from fastmcp.server.auth import AccessToken, AuthProvider, TokenVerifier
from fastmcp.server.middleware import Middleware
from fastmcp.tools import Tool
from fastmcp.tools.tool_transform import ArgTransform
from fastmcp.utilities.lifespan import combine_lifespans
from pydantic import Field

from devops_cli.ai.mcp.brain_endpoint import BrainEndpointMiddleware
from devops_cli.ai.mcp.generator import REPO_MAX_LENGTH
from devops_cli.ai.mcp.roles import JOB_ROLES, ROLE_BRAIN, tools_for_role
from devops_cli.ai.mcp.server import ArgumentContractMiddleware, mcp
from devops_cli.config.constants import CONST_K8S_SUBDOMAIN_RE
from devops_cli.exceptions import SecurityError
from devops_cli.lang import ERRORS, HELP
from devops_cli.roadmap.brain_store import WORKSTATION_CLIENT
from devops_cli.roadmap.tools import TOOLS

logger = logging.getLogger(__name__)

# The path of the MCP endpoint below the path of the role.
_ENDPOINT_PATH: Final = "/mcp"
# The route of the readiness probe; it needs no token (`k8s/devops/mcp-server/deployment.yaml`).
_HEALTH_PATH: Final = "/healthz"
# A shorter token is easy to guess. `openssl rand -hex 32` gives 64 characters.
_MIN_TOKEN_LENGTH: Final = 32
# The one caller that the bearer token names: the gateway in front of the server.
_CLIENT_ID: Final = "mcp-gateway"
# The one client that the brain token names (decision 6 of #9643). The commands of the brain tools
# send their proposals as this client (`brain_store.WORKSTATION_CLIENT`), so no argument names one.
BRAIN_CLIENT_ID: Final = WORKSTATION_CLIENT
# The options that a role endpoint does not publish. A chat client pays for each option in each
# chat, and these give it no data: `dry_run` only plans the command; `json_fields`, `jq_expr`,
# `template` and `color` shape the output for a person at a terminal; `json_output` repeats the
# `--json` that the brain tools always send, or `output_format`; and `follow`, `watch` and
# `interval` hold the call open. `output_format` stays as the one choice of the output form.
_LEFT_OUT_OPTIONS: Final = frozenset(
    {
        "dry_run",
        "json_fields",
        "jq_expr",
        "template",
        "color",
        "json_output",
        "follow",
        "watch",
        "interval",
    }
)
# The option that names a scope whose private brain entries the caller reads. Only the brain role
# publishes it: a job reads the entries of its own repository (#9678, #11659).
_PRIVATE_SCOPE_OPTION: Final = "private_scope"
# The option that names the repository of a GitHub or brain tool. The pod has no git checkout, so
# a call without it cannot find its repository.
_REPO_OPTION: Final = "repo"
# The form of `repo` that `validate_owner_repo` (`src/devops_cli/core/passthrough.py`) accepts:
# owner/name, with no host and no dot in the owner. The tool still runs that check, which also
# refuses a name of `.` or `..`.
_REPO_PATTERN: Final = r"^[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+$"
# The options of `k8s_logs` that only its LogQL mode reads.
_LOGQL_OPTIONS: Final = ("query_arg", "query", "limit", "since")


class BearerTokenVerifier(TokenVerifier):
    """Accepts one bearer token, compared in constant time.

    FastMCP's `StaticTokenVerifier` looks the token up in a dict, which compares it with `==`
    and is documented for tests only. This one compares the SHA-256 digests with
    `hmac.compare_digest`, so the time of a refusal tells nothing about the token or its length.
    """

    def __init__(self, token: str, *, client_id: str = _CLIENT_ID) -> None:
        super().__init__()
        check_token(token, role=ROLE_BRAIN if client_id == BRAIN_CLIENT_ID else None)
        self._client_id = client_id
        self._digest = hashlib.sha256(token.encode()).digest()

    async def verify_token(self, token: str) -> AccessToken | None:
        presented = hashlib.sha256(token.encode()).digest()
        if hmac.compare_digest(presented, self._digest):
            return AccessToken(token=token, client_id=self._client_id, scopes=[])
        return None


class RoleAuditMiddleware(Middleware):
    """Logs each tool call with the role of the server. It logs no argument value, because a
    tool argument can hold a secret (`SECURITY.md`)."""

    def __init__(self, role: str) -> None:
        self._role = role

    async def on_call_tool(self, context: Any, call_next: Any) -> Any:
        logger.info("MCP tool call: role=%s tool=%s", self._role, context.message.name)
        return await call_next(context)


def check_token(token: str | None, role: str | None = None) -> str:
    """The token when it can protect a remote server; else `SecurityError`. The error of the
    brain role names `roadmap.brain.token`, and the other error names `mcp.token`."""
    brain = role == ROLE_BRAIN
    if not token or not token.strip():
        raise SecurityError(ERRORS.mcp.brain_token_required if brain else ERRORS.mcp.token_required)
    if len(token) < _MIN_TOKEN_LENGTH:
        message = ERRORS.mcp.brain_token_too_short if brain else ERRORS.mcp.token_too_short
        raise SecurityError(message.format(minimum=_MIN_TOKEN_LENGTH))
    return token


def resolve_token(role: str | None = None) -> str:
    """The bearer token of `role`: the `roadmap.brain.token` credential for the brain role, and
    the `mcp.token` credential for the job roles. `SecurityError` when it is missing or too
    short. The brain role never reads `mcp.token`."""
    from devops_cli.config.settings import get_mcp_token, get_roadmap_brain_token, load_settings

    settings = load_settings()
    token = get_roadmap_brain_token(settings) if role == ROLE_BRAIN else get_mcp_token(settings)
    return check_token(token.strip() if token else token, role)


def _logs_of_one_pod() -> dict[str, ArgTransform]:
    """The transforms of `k8s_logs`: on a role endpoint, it reads the logs of one named pod.

    The command selects its LogQL mode for `query`, for `query_arg`, and for a `pod` that starts
    with `{` (`_is_logql_request` in `src/devops_cli/commands/k8s/cluster_context.py`). That mode
    reads Loki through `loki.url` or through the Loki datasource of `grafana.url`, and Loki holds
    the logs of each namespace. So the endpoint hides the LogQL options and requires a `pod` that
    is an RFC 1123 subdomain, which a LogQL selector is not.
    """
    pod = ArgTransform(
        type=Annotated[str, Field(pattern=CONST_K8S_SUBDOMAIN_RE.pattern)],
        required=True,
        description=HELP.mcp.role_pod,
    )
    return {name: ArgTransform(hide=True) for name in _LOGQL_OPTIONS} | {"pod": pod}


# The transforms of one tool, which it gets beside the transforms of each role tool.
_TOOL_TRANSFORMS: Final[dict[str, Callable[[], dict[str, ArgTransform]]]] = {
    "k8s_logs": _logs_of_one_pod,
}


def role_tool(tool: Tool, role: str) -> Tool:
    """`tool` in the form that the endpoint of `role` publishes.

    The description is the purpose of the registry entry of the tool. A hidden option keeps the
    default of the stdio tool, and a call that gives one is refused before the tool runs. `repo` is
    a required owner/name. FastMCP tool transformation forwards each call to `tool`, so the call
    runs the same code as on the stdio server.
    """
    options = tool.parameters.get("properties", {})
    left_out = _LEFT_OUT_OPTIONS | (set() if role == ROLE_BRAIN else {_PRIVATE_SCOPE_OPTION})
    transforms = {name: ArgTransform(hide=True) for name in sorted(left_out & set(options))}
    if _REPO_OPTION in options:
        transforms[_REPO_OPTION] = ArgTransform(
            type=Annotated[str, Field(max_length=REPO_MAX_LENGTH, pattern=_REPO_PATTERN)],
            required=True,
            description=HELP.mcp.role_repo,
        )
    if own := _TOOL_TRANSFORMS.get(tool.name):
        transforms |= own()
    return Tool.from_tool(tool, description=TOOLS[tool.name].purpose, transform_args=transforms)


def build_role_server(role: str, *, auth: AuthProvider | None = None) -> FastMCP:
    """A server that holds the tools of `role` and no other tool.

    The tools are the registered objects of the stdio server, so a tool runs the same code on
    either transport. A job role publishes each tool through `role_tool`; the `ops` role, which no
    endpoint serves, keeps the full tools. The server has no domain visibility rule and no hydrate
    tool, and it offers no resource or prompt: a resource runs a command with no role check.
    """
    server = FastMCP(
        name=f"devops-cli-{role}",
        instructions=f"DevOps CLI tools for the '{role}' role.",
        auth=auth,
    )
    for tool in tools_for_role(role, asyncio.run(mcp._list_tools())):
        served = role_tool(tool, role) if role in (*JOB_ROLES, ROLE_BRAIN) else tool
        if role == ROLE_BRAIN:
            # The answer is the JSON of the command with the contract (`with_contract`), and not the
            # `{"result": text}` that the stdio tool declares. A client refuses an answer that does
            # not match the declared schema (#9694).
            served = served.model_copy(update={"output_schema": None})
        server.add_tool(served)
    # The audit is the outer layer, so it also logs a call that the argument contract refuses.
    server.add_middleware(
        BrainEndpointMiddleware(role) if role == ROLE_BRAIN else RoleAuditMiddleware(role)
    )
    server.add_middleware(ArgumentContractMiddleware(server))
    return server


@asynccontextmanager
async def _state_loop_lifespan(_app: Any) -> AsyncIterator[None]:
    """Run the state loop of the brain gauges while the app runs, and stop it at shutdown."""
    from devops_cli.roadmap import brain_state_metrics

    task = asyncio.create_task(brain_state_metrics.state_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


def build_http_app(token: str, role: str | None = None) -> FastAPI:
    """The ASGI app that serves the role endpoints behind the bearer `token`.

    With no `role`, it serves `/<role>/mcp` for each job role. With `role="brain"`, it serves only
    `/brain/mcp`, stateless, and names the client `ws-1` (#9693). A job endpoint keeps one session
    for each client and answers in an event stream, so cancellation stays active and no connection
    sees the state of another connection. A path that is no role endpoint gives 404, and `ops` has
    none.
    """
    brain = role == ROLE_BRAIN
    verifier = (
        BearerTokenVerifier(token, client_id=BRAIN_CLIENT_ID)
        if brain
        else BearerTokenVerifier(token)
    )
    role_apps = {
        served: build_role_server(served, auth=verifier).http_app(
            path=_ENDPOINT_PATH,
            transport="streamable-http",
            json_response=False,
            stateless_http=brain,
        )
        for served in ((ROLE_BRAIN,) if brain else JOB_ROLES)
    }
    app = FastAPI(
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=combine_lifespans(
            *(role_app.lifespan for role_app in role_apps.values()),
            *((_state_loop_lifespan,) if brain else ()),
        ),
    )
    for role, role_app in role_apps.items():
        app.mount(f"/{role}", role_app)

    # The readiness probe of the pod calls this route, and the kubelet holds no token. The app
    # builds each role server before it answers, so a 200 tells that the tools are loaded. The
    # route reads no tool and no setting, and it gives no data (#6066).
    @app.get(_HEALTH_PATH, include_in_schema=False)
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def serve_streamable_http(host: str, port: int, token: str, role: str | None = None) -> None:
    """Serve the role endpoints on `host:port` until the process stops. uvicorn starts through
    the server-start seam, as for `devops serve`."""
    from devops_cli.server.start import get_server_starter

    # The root logger has no handler in this process, so the audit line would go nowhere.
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    get_server_starter().start(build_http_app(token, role), host=host, port=port, log_level="info")
