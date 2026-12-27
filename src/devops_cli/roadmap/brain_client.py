"""The client of the brain endpoint on a workstation (#9694, decision 6 of #9643).

`ask_brain` calls one tool of `roadmap.brain.url` and gives its answer with the contract and the
highest record schema of the server. `call_brain` gives the JSON of the answer only. `ask_brain` is
the only code that sends `roadmap.brain.token`, and it follows these rules:

- **The token goes to one URL.** The setting takes HTTPS, or HTTP to a loopback address. The client
  follows no redirect, and an error, a log line or a span never holds the token or an argument.
- **A refusal is no outage.** A 401, a 403 and a redirect to a login page end the call after one
  request with the settings that repair it (`BrainEndpointRefusedError`).
- **An outage costs one wait.** A timeout, a 5xx, a failed connection and an answer that is not one
  of the endpoint raise `BrainEndpointUnavailableError` and open a pybreaker circuit breaker for
  `DEFAULT_ROADMAP_BRAIN_CLIENT_BREAKER_SECONDS`. Each command is its own process, so the breaker
  keeps the time of the outage in the state folder of the user, in one file for each URL. Only
  `devops brain status` sends its call while the breaker is open (#11657).
- **A cut answer is an error.** An endpoint can drop records of an answer that is too long, or cut
  its text. The client gives no shorter answer in its place (#11720).
- **The older side sets the contract.** The client speaks `BRAIN_CONTRACT`. When the endpoint
  refuses it and names the contract before it, the client asks again with that one. Two contracts
  apart, the error names the side to upgrade. An answer of a newer endpoint prints an upgrade
  notice on standard error.

`devops_cli_brain_client_calls_total` counts each call that the client sent, by outcome.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import httpx2
from platformdirs import user_state_path
from pybreaker import (
    STATE_CLOSED,
    STATE_OPEN,
    CircuitBreaker,
    CircuitBreakerError,
    CircuitMemoryStorage,
)

from devops_cli.config import settings
from devops_cli.config.constants import CONST_APP_NAME
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_BRAIN_CLIENT_BREAKER_SECONDS,
    DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS,
)
from devops_cli.exceptions.roadmap import (
    BrainEndpointError,
    BrainEndpointRecordError,
    BrainEndpointRefusedError,
    BrainEndpointStoreError,
    BrainEndpointUnavailableError,
)
from devops_cli.exceptions.security import SSRFBlockedError
from devops_cli.http.egress import avet_addresses, configured_level
from devops_cli.http.entry import async_http_client
from devops_cli.output import print_warning, write_text_file
from devops_cli.roadmap.brain_contract import (
    BRAIN_CONTRACT,
    CONTRACT_HEADER,
    SCHEMA_REFUSED,
    refused_schema,
    server_contract,
)
from devops_cli.roadmap.brain_store import SCHEMA
from devops_cli.telemetry.instruments import BRAIN_CLIENT_CALLS_TOTAL, emit

_NOT_CONFIGURED: Final = "The brain is not configured: roadmap.brain.url names no endpoint."
_REFUSED: Final = (
    "The brain endpoint refused the client with HTTP {status}. Check the setting "
    "roadmap.brain.token, and that cloudflare.access.bypass_ips holds the address of this network."
)
_UNUSABLE: Final = (
    "The setting roadmap.brain.token holds no token that a request can carry. Store the token of "
    "the brain endpoint with devops config set roadmap.brain.token."
)
_EGRESS: Final = (
    "The egress check refused the address of roadmap.brain.url. Set ai.allow_private_network when "
    "the endpoint is in a private network."
)
_UNAVAILABLE: Final = (
    "The brain endpoint is unavailable ({cause}). Check the setting roadmap.brain.url. The client "
    "sends its next request {seconds:.0f} s after the failure."
)
_NOT_COMPLETE: Final = (
    "The answer of the brain endpoint is not complete: {cause}. Upgrade the endpoint, or ask for "
    "less in one call."
)
_UPGRADE_CLIENT: Final = "Upgrade the client: this devops-cli is older than the brain endpoint."
_UPGRADE_ENDPOINT: Final = (
    "Upgrade the endpoint: the brain endpoint is more than one contract older than this devops-cli."
)
# A status that the endpoint gives while it, or its route, is away.
_AWAY: Final = frozenset({404, 408, 429})
# What the server puts before the text of a command that failed, and the mark of an error line.
_COMMAND_FAILED: Final = re.compile(r"^Command exited with status \d+:\s*(?:✗\s*)?")
_STORE_DOWN: Final = "The brain store "


@dataclass(frozen=True)
class BrainAnswer:
    """The answer of a tool: its JSON with no field of the contract, the contract of the server, and
    the highest record schema that the server reads (None when the answer names none)."""

    value: dict[str, Any]
    contract: int
    max_schema: int | None


def state_folder() -> Path:
    """The folder of the user that holds the state of the brain client."""
    return user_state_path(CONST_APP_NAME) / "brain"


def state_file(kind: str, *key: object) -> Path:
    """The file of the state folder of the user that keeps the `kind` of `key`."""
    digest = hashlib.sha256(json.dumps(key, default=str).encode()).hexdigest()[:16]
    return state_folder() / f"{kind}-{digest}.json"


class _FileStorage(CircuitMemoryStorage):
    """The storage of a breaker that outlives the process: a file with the time of the outage while
    the breaker is open, and no file while it is closed. A damaged file counts as closed."""

    def __init__(self, path: Path) -> None:
        self._path = path
        opened_at = self._read()
        super().__init__(STATE_CLOSED if opened_at is None else STATE_OPEN)
        self._opened_at = opened_at

    def _read(self) -> datetime | None:
        try:
            opened_at = datetime.fromisoformat(json.loads(self._path.read_text())["opened_at"])
            return opened_at if opened_at <= datetime.now(UTC) else None
        except OSError, ValueError, TypeError, KeyError:
            return None

    @property
    def state(self) -> str:
        """The state of the breaker."""
        return self._state

    @state.setter
    def state(self, state: str) -> None:
        self._state = state
        # A state folder that cannot be written costs one more wait, and it stops no call.
        with contextlib.suppress(OSError):
            if state == STATE_OPEN and self._opened_at is not None:
                held = json.dumps({"opened_at": self._opened_at.isoformat()})
                write_text_file(self._path, held, mode=0o600)
            elif state == STATE_CLOSED:
                self._path.unlink(missing_ok=True)


def _token() -> str:
    """The bearer token of the endpoint. A header takes printable ASCII with no space, and the error
    of the HTTP library for another value prints the value, so the check is here."""
    token = (settings.get_roadmap_brain_token(settings.load_settings()) or "").strip()
    if not token or not token.isascii() or not token.isprintable() or " " in token:
        raise BrainEndpointRefusedError(_UNUSABLE)
    return token


def _unavailable(cause: str) -> BrainEndpointUnavailableError:
    return BrainEndpointUnavailableError(
        _UNAVAILABLE.format(cause=cause, seconds=DEFAULT_ROADMAP_BRAIN_CLIENT_BREAKER_SECONDS)
    )


def _status_error(status: int) -> BrainEndpointError | None:
    """The error of an HTTP status; None for one that the MCP client reads."""
    if status in (401, 403) or 300 <= status < 400:
        return BrainEndpointRefusedError(_REFUSED.format(status=status))
    if status == 413:
        return BrainEndpointRecordError(
            "The brain endpoint refused a request that is too large (413).", rule="refused:http_413"
        )
    return _unavailable(f"HTTP {status}") if status in _AWAY or status >= 500 else None


async def _ask(
    url: str, token: str, contract: int, tool: str, arguments: dict[str, Any]
) -> tuple[bool, str]:
    """One tool call in `contract`: whether the tool failed, and its text."""
    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport

    failed: list[BrainEndpointError] = []

    async def check(response: httpx2.Response) -> None:
        # The MCP client tries another request after an HTTP error. This error ends the call.
        if (error := _status_error(response.status_code)) is not None:
            failed.append(error)
            raise error

    def http_client(
        headers: dict[str, str] | None = None,
        timeout: httpx2.Timeout | None = None,
        auth: httpx2.Auth | None = None,
        **_: Any,
    ) -> httpx2.AsyncClient:
        return async_http_client(
            configured_level(),
            headers=headers or {},
            follow_redirects=False,
            event_hooks={"response": [check]},
        )

    transport = StreamableHttpTransport(
        url,
        headers={"Authorization": f"Bearer {token}", CONTRACT_HEADER: str(contract)},
        httpx_client_factory=http_client,
    )
    try:
        async with Client(transport) as client:
            result = await client.call_tool(tool, arguments, raise_on_error=False)
    except Exception:
        if failed:
            raise failed[0] from None
        raise
    texts = (str(getattr(part, "text", "")) for part in result.content)
    return result.is_error, "\n".join(texts)


async def _negotiated(
    url: str, token: str, tool: str, arguments: dict[str, Any]
) -> tuple[bool, str]:
    """The answer of the tool in the contract of the older side, inside one time limit."""
    async with asyncio.timeout(DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS):
        target = httpx2.URL(url).origin
        # An http or https origin always has a port. The 0 is for the type only.
        await avet_addresses(target.host, target.port or 0, configured_level())
        is_error, text = await _ask(url, token, BRAIN_CONTRACT, tool, arguments)
        server = server_contract(text) if is_error else None
        if server == BRAIN_CONTRACT - 1:
            return await _ask(url, token, server, tool, arguments)
    if server is not None:
        raise BrainEndpointError(_UPGRADE_CLIENT if server > BRAIN_CONTRACT else _UPGRADE_ENDPOINT)
    return is_error, text


def _tool_error(text: str) -> BrainEndpointError:
    """The error of a tool that failed, in the words of the command. The server folds a long line,
    so each run of spaces counts as one, and it can put a log line before the error."""
    said = " ".join(_COMMAND_FAILED.sub("", text).split())
    error = BrainEndpointError(said)
    if (at := said.find(_STORE_DOWN)) >= 0:
        error = BrainEndpointStoreError(
            f"The store of the brain endpoint is unavailable: {said[at:]}"
        )
    elif (highest := refused_schema(said)) is not None:
        error = BrainEndpointRecordError(said, rule=SCHEMA_REFUSED, max_schema=highest)
    error.quotes_server = True
    return error


def _missing(answer: dict[str, Any]) -> str | None:
    """What `answer` lacks; None for a whole answer. An endpoint that cuts an answer names the
    number of the records that it dropped. When the rest is no JSON, the endpoint gives the text
    under the key `output` (`with_contract` in `devops_cli.ai.mcp.brain_endpoint`)."""
    if "output" in answer:
        return "it is a text and no JSON"
    meta = answer.get("_meta")
    dropped = meta.get("dropped") if isinstance(meta, dict) else None
    return f"{dropped} records are missing" if dropped else None


def _answer(text: str) -> BrainAnswer:
    """The answer that the JSON object of `text` holds. A cut answer is an error."""
    try:
        answer = json.loads(text)
    except ValueError:
        answer = None
    if not isinstance(answer, dict) or not isinstance(answer.get("contract"), int):
        raise _unavailable("the answer names no contract")
    contract, named = answer.pop("contract"), answer.pop("max_schema", None)
    max_schema = named if isinstance(named, int) else None
    if contract > BRAIN_CONTRACT or (max_schema is not None and max_schema > SCHEMA):
        print_warning(_UPGRADE_CLIENT, to_stderr=True)
    if (missing := _missing(answer)) is not None:
        raise BrainEndpointError(_NOT_COMPLETE.format(cause=missing))
    return BrainAnswer(answer, contract, max_schema)


def _send(url: str, token: str, tool: str, arguments: dict[str, Any]) -> BrainAnswer:
    """Send one call and count its outcome. An error of the MCP library can hold the request with
    its headers, so its text and its chain stay out of the error."""
    from fastmcp.exceptions import FastMCPError, McpError

    outcome = "ok"
    try:
        is_error, text = asyncio.run(_negotiated(url, token, tool, arguments))
        if is_error:
            raise _tool_error(text)
        return _answer(text)
    except BrainEndpointError as exc:
        outcome = exc.outcome
        raise
    except SSRFBlockedError:
        outcome = BrainEndpointRefusedError.outcome
        raise BrainEndpointRefusedError(_EGRESS) from None
    except (
        FastMCPError,
        McpError,
        httpx2.HTTPError,
        ExceptionGroup,
        OSError,
        RuntimeError,
        ValueError,
    ) as exc:
        outcome = BrainEndpointUnavailableError.outcome
        raise _unavailable(type(exc.__cause__ or exc).__name__) from None
    finally:
        emit(BRAIN_CLIENT_CALLS_TOTAL, 1, {"outcome": outcome})


def endpoint_url() -> str | None:
    """The URL of the brain endpoint that the settings name; None when they name none."""
    return settings.load_settings().roadmap.brain.url


def ask_brain(tool: str, arguments: dict[str, Any], *, now: bool = False) -> BrainAnswer:
    """The answer of `tool` of the brain endpoint for `arguments`. A call with no usable answer
    raises a `BrainEndpointError` that names its cause. With `now`, the call goes out while the
    breaker is open, and its outcome sets the breaker as that of each other call does."""
    url = endpoint_url()
    if url is None:
        raise BrainEndpointError(_NOT_CONFIGURED)
    token = _token()
    breaker = CircuitBreaker(
        fail_max=1,
        reset_timeout=DEFAULT_ROADMAP_BRAIN_CLIENT_BREAKER_SECONDS,
        exclude=[lambda exc: not isinstance(exc, BrainEndpointUnavailableError)],
        state_storage=_FileStorage(state_file("breaker", url)),
        throw_new_error_on_trip=False,
    )
    if now:
        breaker.close()
    try:
        return breaker.call(_send, url, token, tool, arguments)
    except CircuitBreakerError:
        raise _unavailable("a call failed a moment ago") from None


def call_brain(tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """The JSON of the answer that `ask_brain` gives."""
    return ask_brain(tool, arguments).value


__all__ = [
    "BrainAnswer",
    "ask_brain",
    "call_brain",
    "endpoint_url",
    "state_file",
    "state_folder",
]
