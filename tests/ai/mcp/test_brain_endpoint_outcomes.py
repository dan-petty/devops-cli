"""The outcome that the brain endpoint counts for each call (#11802).

SLO `brain-mcp-availability` counts `error` and `unavailable` as failures of the endpoint. So a
mistake of the client has another outcome, and an outage of the store never has it. A search whose
docs tier failed is `degraded`, and one whose docs tier is off is `ok` (#11847). The first part
scripts the exit code of the command. The second part runs the real commands over the in-memory
Valkey, because the command decides which exit code an outage gets.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from devops_cli.ai.mcp import brain_endpoint
from devops_cli.ai.mcp.dispatcher import (
    ResourceSubscriptionManager,
    devops_sub_args,
    install_mcp_dispatcher,
    reset_mcp_dispatcher,
)
from devops_cli.ai.mcp.remote import build_http_app
from devops_cli.config.constants import CONST_EXIT_NO_INPUT, CONST_EXIT_TEMPFAIL, CONST_EXIT_USAGE
from tests.support.embedding_replies import serve
from tests.support.fakes.brain_endpoint import BRAIN_TOKEN
from tests.support.fakes.qdrant import serving_qdrant

if TYPE_CHECKING:
    from fakeredis import FakeServer

    from tests.support.fakes.http import WebFake
    from tests.support.fakes.mcp_dispatcher import DispatcherFake

REPO = "acme/widgets"
_ONE_VECTOR = {"data": [{"index": 0, "embedding": [1.0, 0.0, 0.0, 0.0]}]}
SHOW = {"entry_id": "entry:e1", "repo": REPO}
LIST = {"repo": REPO}
DIGEST = {"repo": REPO, "harness": "claude-code"}

Outcome = Callable[[str, dict[str, Any]], tuple[str, dict[str, Any]]]


@pytest.fixture
def call(monkeypatch: pytest.MonkeyPatch) -> Iterator[Outcome]:
    """Call one tool of the endpoint, and give the one outcome that it counted and the result."""
    counted: list[dict[str, str]] = []

    def emit(instrument: Any, _value: float, labels: dict[str, str]) -> None:
        if instrument.name == "devops_cli_brain_mcp_requests_total":
            counted.append(labels)

    monkeypatch.setattr(brain_endpoint, "emit", emit)
    headers = {
        "Authorization": f"Bearer {BRAIN_TOKEN}",
        "Accept": "application/json, text/event-stream",
    }

    with TestClient(build_http_app(BRAIN_TOKEN, role="brain")) as client:

        def ask(tool: str, arguments: dict[str, Any]) -> tuple[str, dict[str, Any]]:
            counted.clear()
            params = {"name": tool, "arguments": arguments}
            body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
            answer = client.post("/brain/mcp", headers=headers, json=body)
            data = next(line for line in answer.text.splitlines() if line.startswith("data: {"))
            assert [labels["tool"] for labels in counted] == [tool]
            result: dict[str, Any] = json.loads(data.removeprefix("data: "))["result"]
            return counted[0]["outcome"], result

        yield ask


# ── the exit code of the command ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("exit_code", "outcome"),
    [
        (CONST_EXIT_NO_INPUT, "missing"),
        (CONST_EXIT_USAGE, "refused"),
        (1, "error"),
        (CONST_EXIT_TEMPFAIL, "error"),
        (137, "error"),
    ],
)
def test_a_command_that_fails_counts_by_its_exit_code_and_not_by_its_text(
    call: Outcome, mcp_dispatcher: DispatcherFake, exit_code: int, outcome: str
) -> None:
    """Each command prints the text of a missing entry, so only the exit code tells them apart. The
    client still gets the text as an error."""
    text = f"The brain of {REPO} holds no entry entry:e1."
    mcp_dispatcher.answer(text, exit_code=exit_code, command=("brain", "show"))

    counted, result = call("brain_show", SHOW)

    assert (counted, result["isError"], text in result["content"][0]["text"]) == (
        outcome,
        True,
        True,
    )


def test_a_time_out_and_a_dispatch_that_breaks_count_as_an_error(
    call: Outcome, mcp_dispatcher: DispatcherFake
) -> None:
    """A command that outlasts its timeout, and a fault of the server, are no mistake of the
    client."""
    mcp_dispatcher.time_out(("brain", "list"))
    mcp_dispatcher.fail(RuntimeError("no thread"), ("brain", "digest"))

    assert (call("brain_list", LIST)[0], call("brain_digest", DIGEST)[0]) == ("error", "error")


@pytest.mark.parametrize("printed", ["Success", "[]", "null", "", 'a log line\n{"entries": []}'])
def test_an_answer_that_is_no_json_object_counts_as_an_error(
    call: Outcome, mcp_dispatcher: DispatcherFake, printed: str
) -> None:
    """The client refuses an answer that has only the text under `output`, so it is no good one."""
    mcp_dispatcher.answer(printed, command=("brain", "list"))

    counted, result = call("brain_list", LIST)

    assert (counted, "output" in result["structuredContent"]) == ("error", True)


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("brain_show", {"repo": REPO}),
        ("brain_list", {}),
        ("brain_show", {**SHOW, "entry": "e1"}),
        ("brain_show", {**SHOW, "entry_id": "--help"}),
        ("brain_list", {**LIST, "limit": 100_000}),
    ],
    ids=[
        "no id",
        "no repository",
        "unknown argument",
        "an option as the id",
        "a limit above the most",
    ],
)
def test_an_argument_that_the_tool_does_not_take_counts_as_refused(
    call: Outcome, mcp_dispatcher: DispatcherFake, tool: str, arguments: dict[str, Any]
) -> None:
    """The server refuses the arguments before a command runs."""
    counted, result = call(tool, arguments)

    assert (counted, result["isError"], mcp_dispatcher.call_count) == ("refused", True, 0)


# ── the real commands over the store ──────────────────────────────────────────────────────


class _InProcess:
    """A dispatcher that runs the command line in this process, over the store of the test."""

    subscriptions = ResourceSubscriptionManager()

    def dispatch(
        self, cmd: list[str], timeout: float = 0, env: dict[str, str] | None = None
    ) -> tuple[int, str]:
        from devops_cli.main import app

        result = CliRunner().invoke(app, devops_sub_args(cmd))
        return result.exit_code, result.stdout if result.exit_code == 0 else result.output


@pytest.fixture
def commands(
    roadmap_state_valkey: Any,
    keyring_store: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Any,
) -> Iterator[None]:
    """The endpoint as in its pod: it logs in as `brainmcp`, serves the private repository `REPO`,
    and its working folder is no checkout."""
    from devops_cli.ai.rag import scope
    from devops_cli.config.constants import CONST_ROADMAP_BRAIN_ENDPOINT_USER

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STATE_USER", CONST_ROADMAP_BRAIN_ENDPOINT_USER)
    monkeypatch.setattr(scope, "repository_visibility", lambda repo: "private")
    monkeypatch.chdir(tmp_path)
    install_mcp_dispatcher(_InProcess())
    try:
        yield
    finally:
        reset_mcp_dispatcher()


_IDS = ("item:8", "entry:none", "proposal:none", "tool:none", "none")


@pytest.mark.usefixtures("commands")
def test_an_id_that_the_brain_does_not_hold_counts_as_missing(call: Outcome) -> None:
    """The store answers and holds no such entry, for each form of an id."""
    found = [call("brain_show", {"entry_id": entry, "repo": REPO}) for entry in _IDS]

    assert [outcome for outcome, _ in found] == ["missing"] * len(_IDS)
    assert all("holds no entry" in result["content"][0]["text"] for _, result in found)


@pytest.mark.usefixtures("commands")
def test_a_store_that_does_not_answer_counts_as_an_error_for_each_read(
    call: Outcome, valkey_server: FakeServer
) -> None:
    """While the store is down, nobody knows whether the brain holds the entry. So `brain_show`
    gives the error of the store, and never the text or the outcome of a missing entry."""
    valkey_server.connected = False

    answers = [
        *(call("brain_show", {"entry_id": entry, "repo": REPO}) for entry in _IDS[:3]),
        call("brain_list", LIST),
        call("brain_list", {**LIST, "own_ids": True}),
        call("brain_digest", DIGEST),
    ]
    valkey_server.connected = True

    texts = [" ".join(result["content"][0]["text"].split()) for _, result in answers]
    assert [outcome for outcome, _ in answers] == ["error"] * 6
    assert [("The brain store" in text, "no entry" in text) for text in texts] == [
        (True, False)
    ] * 6


@pytest.mark.usefixtures("commands")
@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("brain_list", {**LIST, "fields": "secret"}),
        ("brain_show", {**SHOW, "repo": "no-owner"}),
        ("brain_show", {**SHOW, "private_scope": "no-owner"}),
        ("brain_list", {"repo": "acme/unserved", "own_ids": True}),
    ],
    ids=["fields", "repo", "private scope", "own ids of a repository that is not served"],
)
def test_an_argument_that_the_command_refuses_counts_as_refused(
    call: Outcome, tool: str, arguments: dict[str, Any]
) -> None:
    """An unknown field, a repository with no owner and one that the brain does not serve pass the
    schema of the tool, and the command exits with the code of a wrong argument."""
    assert call(tool, arguments)[0] == "refused"


@pytest.mark.usefixtures("commands")
@pytest.mark.parametrize(
    ("state", "outcome", "unavailable"),
    [
        ("the embedding answers 401", "degraded", ["docs", "decisions"]),
        ("Qdrant answers 403", "degraded", ["docs", "decisions"]),
        ("Qdrant is down", "degraded", ["docs", "decisions"]),
        ("off", "ok", None),
    ],
)
def test_a_search_counts_as_degraded_only_when_its_docs_tier_failed(
    call: Outcome,
    config: Callable[..., Any],
    web: WebFake,
    state: str,
    outcome: str,
    unavailable: list[str] | None,
) -> None:
    """The brain index answers in each case. A docs tier that is off by the settings is no failure
    of the endpoint."""
    from devops_cli.roadmap.brain_service import _open_retriever

    status = 401 if state == "the embedding answers 401" else 200
    serve(web, lambda _request: httpx2.Response(status, json=_ONE_VECTOR))
    with serving_qdrant() as served:
        config(
            ai={
                "provider": "gateway",
                "gateway_url": "http://127.0.0.1:4000/v1",
                "rag": {"enabled": state != "off"},
            },
            qdrant={"url": served.url},
        )
        if state == "Qdrant answers 403":
            # The store lists its collections, and refuses a read of the one of the docs.
            assert _open_retriever() is not None
        served.error_statuses = {"Qdrant answers 403": [403] * 9, "Qdrant is down": [503] * 9}.get(
            state, []
        )

        counted, result = call("brain_search", {"text": "token budget", "repo": REPO})

    answer = result["structuredContent"]
    assert (counted, answer["tier"], answer.get("unavailable")) == (outcome, "shared", unavailable)
