"""One gateway model answers over many event loops (#11635).

A connection of an HTTP client belongs to the event loop that opened it. Each turn of a chat and
each case of a gold run ends its event loop, and the next one runs on a new loop. The model fake
opens no connection, so these tests use a real client and a real server on loopback, which keeps
its connections open.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.models.fallback import FallbackModel

from devops_cli.ai import pydantic_ai_bridge
from devops_cli.ai.client.factory import build_agent, get_task_model
from devops_cli.ai.models.ollama import create_ollama_model
from devops_cli.ai.pydantic_ai_bridge import close_model_http_client, managed_thread_event_loop
from devops_cli.commands.ai import _run_interactive_chat_turn
from devops_cli.roadmap.resolve_answer import AnswerReply
from devops_cli.roadmap.resolve_eval import GoldSet, evaluate_gold_set, load_gold_set
from devops_cli.roadmap.resolve_match import PLANTED_PAIRS
from tests.support.resolve_gold import recorded


class ChatServer:
    """An OpenAI-compatible chat server. `replies` holds the text of each next reply, and a request
    with no text left gets `ok`. The reply `REFUSED` answers HTTP 400. `connections` holds the
    number of open connections."""

    REFUSED = "refused"

    def __init__(self) -> None:
        self.url = ""
        self.requests: list[dict[str, Any]] = []
        self.replies: list[str] = []
        self.connections = 0
        self.lock = threading.Lock()
        self.changed = threading.Condition(self.lock)

    def message(self, body: dict[str, Any]) -> dict[str, Any] | None:
        """The next reply, as a call of the output tool when the request offers one, or None for a
        refused request."""
        text = self.replies.pop(0) if self.replies else "ok"
        if text == self.REFUSED:
            return None
        output = [
            tool["function"]["name"]
            for tool in body.get("tools") or []
            if tool["function"]["name"].startswith("final_result")
        ]
        if not output:
            return {"role": "assistant", "content": text}
        call = {"name": output[0], "arguments": text}
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": "call-1", "type": "function", "function": call}],
        }

    def closed(self) -> bool:
        """Whether each connection ended within 5 seconds."""
        with self.changed:
            return self.changed.wait_for(lambda: self.connections == 0, timeout=5)


def _handler(server: ChatServer) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        # Keep-alive: the client keeps its connection, which belongs to the loop that opened it.
        protocol_version = "HTTP/1.1"

        def setup(self) -> None:
            super().setup()
            with server.changed:
                server.connections += 1

        def finish(self) -> None:
            super().finish()
            with server.changed:
                server.connections -= 1
                server.changed.notify_all()

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            server.requests.append(body)
            message = server.message(body)
            if message is None:
                self._send("application/json", '{"error": {"message": "refused"}}', status=400)
                return
            usage = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
            head = {"id": "chat-1", "created": 1, "model": body["model"], "usage": usage}
            if body.get("stream"):
                for index, call in enumerate(message.get("tool_calls", [])):
                    call["index"] = index
                choice = {"index": 0, "delta": message, "finish_reason": "stop"}
                chunk = head | {"object": "chat.completion.chunk", "choices": [choice]}
                self._send("text/event-stream", f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n")
                return
            choice = {"index": 0, "message": message, "finish_reason": "stop"}
            reply = head | {"object": "chat.completion", "choices": [choice]}
            self._send("application/json", json.dumps(reply))

        def _send(self, content_type: str, text: str, status: int = 200) -> None:
            payload = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:
            return

    return Handler


@pytest.fixture
def chat_server(
    monkeypatch: pytest.MonkeyPatch, config: Callable[..., Path]
) -> Iterator[ChatServer]:
    """A gateway on loopback that the settings name for each task."""
    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _s: "sk-test")
    state = ChatServer()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(state))
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    state.url = f"http://127.0.0.1:{server.server_address[1]}/v1"
    config(ai={"provider": "gateway", "gateway_url": state.url, "model": "test/chat-model"})
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize("model", [None, "cascade"])
@pytest.mark.parametrize("stream", [True, False])
def test_each_turn_of_a_chat_gets_its_reply(
    chat_server: ChatServer, stream: bool, model: str | None
) -> None:
    chat_server.replies = ["one", "two", "three"]
    agent = build_agent(model, task="chat", name="chat")
    assert isinstance(agent.model, FallbackModel) is (model == "cascade")
    history: list[Any] = []

    for prompt in ("p1", "p2", "p3"):
        _run_interactive_chat_turn(agent, False, prompt, history, stream=stream)

    replies = [message.text for message in history if message.kind == "response"]
    assert replies == ["one", "two", "three"]
    assert chat_server.closed()


@pytest.mark.parametrize("stream", [True, False])
def test_a_failed_turn_of_a_chat_closes_its_connection(
    chat_server: ChatServer, stream: bool
) -> None:
    chat_server.replies = [ChatServer.REFUSED]
    agent = build_agent(task="chat", name="chat")

    with pytest.raises(ModelHTTPError, match="status_code: 400"):
        _run_interactive_chat_turn(agent, False, "p", [], stream=stream)

    assert len(chat_server.requests) == 1
    assert chat_server.closed()


@pytest.mark.parametrize("ollama", [False, True])
def test_a_model_answers_again_after_its_client_closed(
    chat_server: ChatServer, ollama: bool
) -> None:
    model = (
        create_ollama_model("test-model", base_url=chat_server.url)
        if ollama
        else get_task_model("refine")
    )
    answers = []
    for _ in range(3):
        with managed_thread_event_loop():
            answers.append(build_agent(model, name="again").run_sync("p").output)
            close_model_http_client(model)
        assert chat_server.closed()

    assert answers == ["ok", "ok", "ok"]


def _verdict(matched: bool) -> str:
    """A verdict of the match judge."""
    return json.dumps({"reason": "The texts.", "pass": matched, "score": float(matched)})


def _part_of_the_gold_set(chat_server: ChatServer) -> GoldSet:
    """Three gold cases, and in `chat_server` the verdicts on the planted pairs, then the recorded
    reply and the verdict of each case."""
    gold = load_gold_set()
    cases = [case for case in gold.cases if case.expected_class == "K_DOC"][:3]
    assert len(cases) == 3
    chat_server.replies = [_verdict(pair.matches) for pair in PLANTED_PAIRS]
    for case in cases:
        reply = recorded(case)
        assert isinstance(reply, AnswerReply)
        chat_server.replies += [reply.model_dump_json(), _verdict(True)]
    return GoldSet.model_validate(
        gold.model_dump(mode="json", by_alias=True)
        | {"cases": [case.model_dump(mode="json", by_alias=True) for case in cases]}
    )


@pytest.mark.live("git")
def test_each_live_gold_case_gets_its_reply_and_closes_its_connections(
    chat_server: ChatServer,
) -> None:
    part = _part_of_the_gold_set(chat_server)

    report = evaluate_gold_set(part, write_score=False)

    assert report.misses == ()
    assert report.score.matched == 3
    assert len(chat_server.requests) == len(PLANTED_PAIRS) + 2 * 3
    assert chat_server.replies == []
    assert chat_server.closed()


@pytest.mark.live("git")
def test_a_gold_case_that_the_spend_cap_stops_closes_its_connection(
    chat_server: ChatServer, config: Callable[..., Path]
) -> None:
    price = {"prompt_usd_per_million": 600_000.0}
    config(ai={"price_overrides": {"test/chat-model": price}})

    report = evaluate_gold_set(_part_of_the_gold_set(chat_server), write_score=False)

    assert report.stopped == "spend_cap"
    assert len(chat_server.requests) == 1
    assert chat_server.closed()
