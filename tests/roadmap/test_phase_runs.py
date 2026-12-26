"""The runs that a model phase makes at the same time (#11390): their context and their clients.
`test_roadmap_refine_proposal_runs.py` proves the end of a process with a run that hangs."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai import pydantic_ai_bridge
from devops_cli.ai.client import get_llm_client
from devops_cli.ai.client.factory import build_agent, get_task_model
from devops_cli.ai.client.structured import StructuredReply
from devops_cli.github.request_scope import request_labels, request_scope
from devops_cli.roadmap.job_result import AttemptContext, attempt_context, record_attempt_ai
from devops_cli.roadmap.phases.parallel import runs_at_once
from devops_cli.telemetry.repo_context import current_repo, repo_scope
from devops_cli.telemetry.tracer import get_tracer, trace_span


class Answer(StructuredReply):
    text: str


def test_each_run_has_the_context_of_the_phase_and_a_tally_of_its_own() -> None:
    """The labels, the repository and the open span of the phase are in each run, and the spend of
    a run is only in its own tally."""
    barrier = threading.Barrier(3, timeout=30)

    def work(tally: AttemptContext) -> dict[str, Any]:
        number = barrier.wait() + 1
        record_attempt_ai(100 * number, 0.0)
        repo = current_repo()
        return {
            "repo": repo and repo.display,
            "labels": request_labels(),
            "trace": get_tracer().current_trace_id,
            "daemon": threading.current_thread().daemon,
            "thread": threading.get_ident(),
            "tokens": (tally.tokens, 100 * number),
        }

    with (
        attempt_context() as outer,
        repo_scope("example/app"),
        request_scope(repo="example/app", row="refine"),
        trace_span("phase"),
    ):
        trace = get_tracer().current_trace_id
        ends = runs_at_once(work, count=3, seconds=30)

    results = [end.result for end in ends if end.result is not None]
    assert [end.late for end in ends] == [False] * 3
    assert len({result.pop("thread") for result in results}) == 3
    assert sorted(result["tokens"] for result in results) == [(100, 100), (200, 200), (300, 300)]
    assert sorted(end.tally.tokens for end in ends) == [100, 200, 300]
    assert outer.tokens == 0
    for result in results:
        del result["tokens"]
        assert result == {
            "repo": "example/app",
            "labels": {"repo": "example/app", "row": "refine"},
            "trace": trace,
            "daemon": True,
        }


def test_an_error_of_a_run_is_in_its_end_and_not_in_the_other_run() -> None:
    def work(_tally: AttemptContext) -> str:
        if threading.current_thread().name.endswith("-2"):
            raise SystemExit("stop")
        return "done"

    first, second = runs_at_once(work, count=2, seconds=30)

    assert (first.result, first.error, first.late) == ("done", None, False)
    assert (second.result, str(second.error), second.late) == (None, "stop", False)


# ── The clients of the runs ───────────────────────────────────────────────────────────────


class _Gateway:
    """An OpenAI-compatible server on loopback that answers no request before `at_once` requests
    are open, so a client that takes one request at a time gets no answer."""

    def __init__(self, at_once: int) -> None:
        self.barrier = threading.Barrier(at_once, timeout=30)
        self.requests: list[dict[str, Any]] = []


def _handler(gateway: _Gateway) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            gateway.requests.append(body)
            gateway.barrier.wait()
            usage = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
            head = {"id": "chat-1", "created": 1, "model": body["model"], "usage": usage}
            message = {"role": "assistant", "content": '{"text": "ok"}'}
            choice = {"index": 0, "finish_reason": "stop"}
            if body.get("stream"):
                chunk = head | {"object": "chat.completion.chunk"}
                chunk["choices"] = [choice | {"delta": message}]
                kind, text = "text/event-stream", f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n"
            else:
                reply = head | {"object": "chat.completion"}
                reply["choices"] = [choice | {"message": message}]
                kind, text = "application/json", json.dumps(reply)
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(text.encode())))
            # The client closes this connection before its event loop ends.
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(text.encode())

        def log_message(self, format: str, *args: Any) -> None:
            return

    return Handler


@pytest.fixture
def gateway(monkeypatch: pytest.MonkeyPatch, config: Callable[..., Path]) -> Iterator[_Gateway]:
    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _settings: "sk-test")
    state = _Gateway(at_once=3)
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(state))
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}/v1"
    config(ai={"provider": "gateway", "gateway_url": url, "model": "test/chat-model"})
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_the_runs_call_a_real_gateway_at_the_same_time(gateway: _Gateway) -> None:
    """Each run makes the two calls of a proposal run, the structured call and an agent run, with
    a client of its own on an event loop of its own (#11635)."""

    def work(_tally: AttemptContext) -> tuple[str, str]:
        client = get_llm_client(task="refine", api_key="sk-test", cache_enabled=False)
        structured = client.chat_structured("system", "prompt", Answer)
        agent = build_agent(get_task_model("refine"), name="again")
        return structured.text, agent.run_sync("prompt").output

    for _round in range(2):
        ends = runs_at_once(work, count=3, seconds=60)

        assert [end.error for end in ends] == [None] * 3
        assert [end.result for end in ends] == [("ok", '{"text": "ok"}')] * 3
        assert [end.tally.model_calls for end in ends] == [2] * 3
    assert len(gateway.requests) == 12
