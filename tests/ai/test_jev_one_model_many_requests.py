"""One Jev model answers every request that it gets (#4319, #4309, #5282).

The HTTP client of a model belongs to an event loop. `httpx2.MockTransport` has no loop, so the
fake HTTP edge cannot show a request that runs on a closed loop. These tests send the requests via
`build_agent(...).run_sync(...)` to a real server on loopback, which keeps one thread loop alive
without needing a `BlockingPortal`.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from pydantic import BaseModel, Field

from devops_cli.ai import pydantic_ai_bridge
from devops_cli.ai.client.factory import build_agent
from devops_cli.ai.jev import create_jev_model
from devops_cli.ai.pydantic_ai_bridge import close_model_http_client
from devops_cli.config.settings import Settings

PASSAGES = ["The page is blank after Pay.", "The sky is blue."]


class _BugOut(BaseModel):
    is_bug: float = Field(ge=0, le=1, description="Is this a software defect?")


@pytest.fixture
def loopback_gateway(monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    """Settings that point the gateway at a server on loopback that says `yes` to each question."""
    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _s: "sk-test")

    class Handler(BaseHTTPRequestHandler):
        # Keep-alive: the client keeps its connection, which belongs to the loop that opened it.
        protocol_version = "HTTP/1.1"

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            answer: dict[str, Any] = {
                "model": "typesafe/jev-1.14-20261014",
                "answers": {
                    name: {"type": "noul", "noul": 0.9, "confidence": 0.9}
                    for name in body["questions"]
                },
                "usage": {"input_tokens": 1, "output_tokens": 1},
            }
            payload = json.dumps(answer).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    settings = Settings()
    settings.ai.provider = "gateway"
    settings.ai.gateway_url = f"http://127.0.0.1:{server.server_address[1]}/v1"
    try:
        yield settings
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_agent_run_sync_answers_twice_with_one_model(loopback_gateway: Settings) -> None:
    """Two `Agent.run_sync` runs reuse one `SystemOneModel` against a loopback keep-alive server."""
    model = create_jev_model(settings=loopback_gateway)
    agent = build_agent(
        model,
        output_type=_BugOut,
        settings=loopback_gateway,
        request_type="decision",
        name="test_agent",
    )

    try:
        answers = [agent.run_sync(PASSAGES[0]).output.is_bug for _ in range(2)]
    finally:
        close_model_http_client(model)

    assert answers == [0.9, 0.9]


def test_fresh_models_from_settings_answer_across_runs(loopback_gateway: Settings) -> None:
    """Consecutive calls building Jev models from `settings` both succeed on the thread loop."""
    models = [create_jev_model(settings=loopback_gateway) for _ in range(2)]
    try:
        results = [
            build_agent(
                model,
                output_type=_BugOut,
                settings=loopback_gateway,
                request_type="decision",
                name="test_agent",
            ).run_sync(PASSAGES[0])
            for model in models
        ]
    finally:
        for model in models:
            close_model_http_client(model)

    assert [r.response.model_name for r in results] == ["typesafe/jev-1.14-20261014"] * 2


def test_a_failing_request_raises_and_next_call_succeeds(loopback_gateway: Settings) -> None:
    """A failing model request raises to the caller, and a subsequent run succeeds cleanly."""
    from pydantic_ai.models.function import FunctionModel

    def broken(_messages: Any, _info: Any) -> Any:
        raise ValueError("no answer")

    failing_agent = build_agent(
        FunctionModel(broken), output_type=_BugOut, request_type="decision", name="test_agent"
    )
    with pytest.raises(ValueError, match="no answer"):
        failing_agent.run_sync("x")

    model = create_jev_model(settings=loopback_gateway)
    try:
        ok = build_agent(
            model,
            output_type=_BugOut,
            settings=loopback_gateway,
            request_type="decision",
            name="test_agent",
        ).run_sync("x")
    finally:
        close_model_http_client(model)
    assert ok.output.is_bug == 0.9
