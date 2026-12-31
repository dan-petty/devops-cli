"""The brain endpoint faked for a workstation client, and the `brain_endpoint` fixture (#9694).

The fake is the real app of the endpoint (`build_http_app(token, role="brain")`) behind the web
fake. So the token check, the contract check and the form of each answer are the ones of the
server, and a test scripts only what the command of a tool prints (`answer`, `refuse_command`).
`fail_with` and `time_out` stand for the proxy and the network before the app.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any, Final

import httpx2
import pytest

if TYPE_CHECKING:
    from starlette.testclient import TestClient

    from tests.support.fakes.http import WebFake
    from tests.support.fakes.mcp_dispatcher import DispatcherFake

BRAIN_URL: Final = "https://brain.example.com/brain/mcp"
BRAIN_TOKEN: Final = "brain-" + "c" * 40
MCP_TOKEN: Final = "other-" + "m" * 40
_CLIENT_TIMEOUT_SECONDS: Final = 60.0
_SERVER_BUDGET_SECONDS: Final = 30.0


class BrainEndpointFake:
    """The app of the brain endpoint at `BRAIN_URL`, and what reached it."""

    def __init__(self, web: WebFake, dispatcher: DispatcherFake, app: TestClient) -> None:
        self._web = web
        self._dispatcher = dispatcher
        self._app = app
        self._status: tuple[int, dict[str, str]] | None = None
        web.serve(self._serve)

    def _serve(self, request: httpx2.Request) -> httpx2.Response | None:
        if str(request.url) != BRAIN_URL:
            return None
        if self._status is not None:
            status, headers = self._status
            return httpx2.Response(status, headers=headers)
        headers = {
            name: value
            for name, value in request.headers.items()
            if name.lower() not in {"host", "content-length"}
        }
        reply = self._app.request(
            request.method, "/brain/mcp", content=request.read(), headers=headers
        )
        kept = {"content-type": reply.headers.get("content-type", "")}
        return httpx2.Response(reply.status_code, headers=kept, content=reply.content)

    def answer(self, command: str, value: dict[str, Any], holds: str = "") -> None:
        """Script the JSON that `devops brain <command>` prints on the server. With `holds`, only a
        command that holds that word, such as the cursor of a page, gets this answer."""
        self._dispatcher.answer(json.dumps(value), command=("brain", command), holds=holds)

    def refuse_command(self, command: str, text: str, holds: str = "") -> None:
        """Script a `devops brain <command>` that prints `text` and exits 1 on the server. With
        `holds`, only a command that holds that word gets this answer."""
        self._dispatcher.answer(text, exit_code=1, command=("brain", command), holds=holds)

    def fail_with(self, status: int, headers: dict[str, str] | None = None) -> None:
        """Answer each request with `status`, as a proxy before the app does."""
        self._status = (status, headers or {})

    def time_out(self) -> None:
        """Let each request time out."""
        self._web.time_out(BRAIN_URL)

    def recover(self) -> None:
        """Let the app answer again."""
        self._status = None
        self._web.failures.clear()

    @property
    def requests(self) -> list[httpx2.Request]:
        """Each request that a client sent, to any URL."""
        return self._web.sent

    @property
    def commands(self) -> list[tuple[str, ...]]:
        """The arguments after `devops` of each command that a tool call started."""
        return [call.sub_args for call in self._dispatcher.calls]


@pytest.fixture
def brain_endpoint(
    web: WebFake,
    mcp_dispatcher: DispatcherFake,
    keyring_store: object,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[BrainEndpointFake]:
    """A workstation whose settings name the fake brain endpoint and its token, and which also holds
    another value for `mcp.token`."""
    from starlette.testclient import TestClient

    from devops_cli.ai.mcp.remote import build_http_app
    from devops_cli.roadmap import brain_client

    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_URL", BRAIN_URL)
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_TOKEN", BRAIN_TOKEN)
    monkeypatch.setenv("DEVOPS_CLI_MCP_TOKEN", MCP_TOKEN)
    monkeypatch.setenv(
        "DEVOPS_CLI_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS", str(_SERVER_BUDGET_SECONDS)
    )
    monkeypatch.setattr(
        brain_client, "DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS", _CLIENT_TIMEOUT_SECONDS
    )
    with TestClient(build_http_app(BRAIN_TOKEN, role="brain")) as app:
        yield BrainEndpointFake(web, mcp_dispatcher, app)
