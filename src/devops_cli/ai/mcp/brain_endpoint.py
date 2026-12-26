"""The middleware of the brain endpoint `/brain/mcp` (#9693, decision 6 of #9643).

One layer wraps each tool call of the brain role. It does six things:

- It checks the contract. A client can send the integer in the header `X-Brain-Contract`. The
  server accepts the current and the previous contract, and a call with another value gets an
  upgrade message before a tool runs. A call with no header speaks the current contract.
- It gives the call a bound of `CONST_MCP_MAX_BRAIN_OUTPUT_CHARS`, so the client gets the whole
  answer of the command. The answer of each other server has at most 4,000 characters (#11720).
- It takes the stdout of a command that succeeds as the answer, because the client parses it. Each
  other server also gives the lines of stderr (#11799).
- It adds `contract` and `max_schema` to the JSON answer of the tool, so a client sees what the
  server reads (`brain_store.SCHEMA`).
- It logs the role, the tool, the client, the outcome and the duration, and it puts the client and
  the outcome on the span of the call. It logs and records no argument value and no entry text,
  because an argument of a brain tool is the text of a note (`SECURITY.md`).
- It counts the call and its duration for the state metrics of the endpoint.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Final

from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_access_token, get_http_request
from fastmcp.server.middleware import Middleware
from fastmcp.tools import ToolResult
from opentelemetry import trace

from devops_cli.ai.mcp.dispatcher import stdout_is_the_answer
from devops_cli.ai.mcp.server import max_output_chars
from devops_cli.config.constants import CONST_MCP_MAX_BRAIN_OUTPUT_CHARS
from devops_cli.roadmap.brain_contract import BRAIN_CONTRACT, CONTRACT_HEADER, refusal_text
from devops_cli.roadmap.brain_store import SCHEMA
from devops_cli.telemetry.instruments import (
    BRAIN_MCP_REQUEST_DURATION_SECONDS,
    BRAIN_MCP_REQUESTS_TOTAL,
    emit,
)

logger = logging.getLogger("devops_cli.ai.mcp.remote")

_UNKNOWN_CLIENT: Final = "unknown"

OUTCOME_OK: Final = "ok"
OUTCOME_ERROR: Final = "error"
OUTCOME_REFUSED: Final = "refused"
OUTCOME_DEGRADED: Final = "degraded"
OUTCOME_UNAVAILABLE: Final = "unavailable"


def _client_of_the_call() -> str:
    """The client that the bearer token names, or `unknown` when the call has no token."""
    token = get_access_token()
    return token.client_id if token is not None and token.client_id else _UNKNOWN_CLIENT


def _contract_of_the_call() -> int:
    """The contract that the client speaks. A missing header means the current contract, and a
    value that is no integer is refused as the contract -1."""
    try:
        raw = get_http_request().headers.get(CONTRACT_HEADER)
    except RuntimeError:
        return BRAIN_CONTRACT
    if raw is None:
        return BRAIN_CONTRACT
    try:
        return int(raw)
    except ValueError:
        return -1


def _outcome_of(answer: dict[str, Any]) -> str:
    """`degraded` when a tier of the search is missing, `unavailable` when no tier answered, and
    `ok` for any other answer."""
    if not answer.get("unavailable"):
        return OUTCOME_OK
    return OUTCOME_UNAVAILABLE if answer.get("tier") == "unavailable" else OUTCOME_DEGRADED


def with_contract(result: ToolResult) -> tuple[ToolResult, str]:
    """`result` with `contract` and `max_schema` added to its JSON object, and the outcome of the
    answer. An answer that is not a JSON object is wrapped in one under the key `output`."""
    fields = {"contract": BRAIN_CONTRACT, "max_schema": SCHEMA}
    text = next(
        (str(getattr(c, "text", "")) for c in result.content if getattr(c, "type", "") == "text"),
        "",
    )
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    body: dict[str, Any] = (
        {**parsed, **fields} if isinstance(parsed, dict) else {**fields, "output": text}
    )
    return ToolResult(content=json.dumps(body), structured_content=body), _outcome_of(body)


class BrainEndpointMiddleware(Middleware):
    """The contract, the log, the span fields and the counters of one brain tool call."""

    def __init__(self, role: str) -> None:
        self._role = role

    async def on_call_tool(self, context: Any, call_next: Any) -> Any:
        tool = context.message.name
        client = _client_of_the_call()
        started = time.monotonic()
        outcome = OUTCOME_OK
        try:
            speaks = _contract_of_the_call()
            if speaks not in (BRAIN_CONTRACT, BRAIN_CONTRACT - 1):
                outcome = OUTCOME_REFUSED
                raise ToolError(refusal_text(BRAIN_CONTRACT))
            with (
                max_output_chars.set(CONST_MCP_MAX_BRAIN_OUTPUT_CHARS),
                stdout_is_the_answer.set(True),
            ):
                answered, outcome = with_contract(await call_next(context))
            return answered
        except ToolError:
            outcome = OUTCOME_REFUSED if outcome == OUTCOME_REFUSED else OUTCOME_ERROR
            raise
        except Exception:
            outcome = OUTCOME_ERROR
            raise
        finally:
            duration = time.monotonic() - started
            emit(BRAIN_MCP_REQUESTS_TOTAL, 1, {"tool": tool, "outcome": outcome})
            emit(BRAIN_MCP_REQUEST_DURATION_SECONDS, duration, {"tool": tool})
            span = trace.get_current_span()
            span.set_attribute("brain.client", client)
            span.set_attribute("brain.outcome", outcome)
            logger.info(
                "MCP tool call: role=%s tool=%s client=%s outcome=%s duration=%.3f",
                self._role,
                tool,
                client,
                outcome,
                duration,
            )
