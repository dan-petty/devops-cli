"""The client of the brain endpoint (`devops_cli.roadmap.brain_client`, #9694).

Each row of the client failure table of #9643 (decision 6) has a test here or in
`tests/commands/test_brain_endpoint_commands.py`. The server is the real app of the endpoint behind
the web fake, so the token check and the contract check are the ones of the server.
"""

from __future__ import annotations

import asyncio
import json
import logging
import traceback
from typing import TYPE_CHECKING, Any

import httpx2
import pytest

from devops_cli.exceptions.roadmap import (
    BrainEndpointError,
    BrainEndpointRefusedError,
    BrainEndpointStoreError,
    BrainEndpointUnavailableError,
)
from devops_cli.roadmap import brain_client
from devops_cli.roadmap.brain_client import call_brain
from tests.support.fakes.brain_endpoint import BRAIN_TOKEN, BRAIN_URL, MCP_TOKEN

if TYPE_CHECKING:
    from tests.support.fakes.brain_endpoint import BrainEndpointFake
    from tests.support.fakes.clock import ClockFake
    from tests.support.fakes.dns import DnsFake
    from tests.support.fakes.http import WebFake
    from tests.support.fakes.mcp_dispatcher import DispatcherFake
    from tests.support.fakes.otlp import FakeCollector

REPO = "acme/widgets"
QUERY = {"text": "canary-query", "repo": REPO}
FOUND = {"records": [], "tier": "shared"}


def _search() -> dict[str, Any]:
    return call_brain("brain_search", QUERY)


@pytest.fixture
def outcomes(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The outcome of each call that the client counted."""
    seen: list[str] = []
    monkeypatch.setattr(
        brain_client, "emit", lambda instrument, value, labels: seen.append(labels["outcome"])
    )
    return seen


def test_a_call_gives_the_answer_of_the_tool(
    brain_endpoint: BrainEndpointFake, outcomes: list[str]
) -> None:
    """The client starts the tool once and gives its JSON, with no field of the contract."""
    brain_endpoint.answer("search", FOUND)

    assert _search() == FOUND
    assert brain_endpoint.commands == [
        ("brain", "search", "canary-query", "--repo", REPO, "--json")
    ]
    assert outcomes == ["ok"]


def test_the_client_sends_the_brain_token_and_never_the_mcp_token(
    brain_endpoint: BrainEndpointFake,
) -> None:
    """Each request carries the value of `roadmap.brain.token` and the contract of the client, and no
    header holds the value of `mcp.token`."""
    brain_endpoint.answer("search", FOUND)

    _search()

    sent = [dict(request.headers) for request in brain_endpoint.requests]
    assert {headers["authorization"] for headers in sent} == {f"Bearer {BRAIN_TOKEN}"}
    assert {headers["x-brain-contract"] for headers in sent} == {"1"}
    assert MCP_TOKEN not in json.dumps(sent)


@pytest.mark.parametrize("token", ["", "  \n", "brain-\x00value", "brain value", "brain-é"])
def test_a_token_that_cannot_be_sent_stops_the_call_and_is_not_printed(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch, token: str
) -> None:
    """With no token, or with one that is no header value, the client sends no request. The error
    names the setting and holds no part of the value."""
    from devops_cli.config import settings

    monkeypatch.setattr(settings, "get_roadmap_brain_token", lambda _settings: token)

    with pytest.raises(BrainEndpointRefusedError, match=r"roadmap\.brain\.token") as caught:
        _search()

    assert brain_endpoint.requests == []
    assert ("value" in str(caught.value), "é" in str(caught.value)) == (False, False)


@pytest.mark.parametrize("status", [401, 403])
def test_a_refused_credential_is_sent_once_and_names_both_settings(
    brain_endpoint: BrainEndpointFake, outcomes: list[str], status: int
) -> None:
    """A 401 and a 403 end the call after one request. They do not open the breaker, so the next
    call reports the same cause and not an outage."""
    brain_endpoint.fail_with(status)

    for _ in range(2):
        with pytest.raises(BrainEndpointRefusedError) as caught:
            _search()
        assert "roadmap.brain.token" in str(caught.value)
        assert "cloudflare.access.bypass_ips" in str(caught.value)
        assert BRAIN_TOKEN not in str(caught.value)

    assert (len(brain_endpoint.requests), outcomes) == (2, ["refused", "refused"])


def test_the_server_refuses_a_wrong_token_and_the_client_does_not_retry(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The app of the endpoint answers 401 to another token, and it sees one request."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_TOKEN", "wrong-" + "w" * 40)

    with pytest.raises(BrainEndpointRefusedError, match="401"):
        _search()

    assert (len(brain_endpoint.requests), brain_endpoint.commands) == (1, [])


@pytest.mark.parametrize(
    "location", ["https://login.example.net/access", BRAIN_URL + "/", "http://brain.example.com/"]
)
def test_a_redirect_is_never_followed(brain_endpoint: BrainEndpointFake, location: str) -> None:
    """A login page of the proxy answers with a redirect. The client follows none, so the token goes
    to the configured URL only, and the error is the one of a refused credential."""
    brain_endpoint.fail_with(302, {"location": location})

    with pytest.raises(BrainEndpointRefusedError, match="302"):
        _search()

    assert [str(request.url) for request in brain_endpoint.requests] == [BRAIN_URL]


def _refuse_connections(endpoint: BrainEndpointFake, web: WebFake) -> None:
    web.refuse(BRAIN_URL)


def _time_out(endpoint: BrainEndpointFake, web: WebFake) -> None:
    endpoint.time_out()


def _bad_gateway(endpoint: BrainEndpointFake, web: WebFake) -> None:
    endpoint.fail_with(502)


def _no_route(endpoint: BrainEndpointFake, web: WebFake) -> None:
    endpoint.fail_with(404)


@pytest.mark.parametrize("outage", [_refuse_connections, _time_out, _bad_gateway, _no_route])
def test_an_outage_opens_the_breaker_for_60_seconds(
    brain_endpoint: BrainEndpointFake,
    web: WebFake,
    clock: ClockFake,
    outcomes: list[str],
    outage: Any,
) -> None:
    """A timeout, a 5xx, a refused connection and a missing route are an outage after one request.
    The next call sends none for 60 s. Then one call tries again, and an answer closes the
    breaker. Each call builds its breaker from the state folder, as a new process does."""
    brain_endpoint.answer("search", FOUND)
    outage(brain_endpoint, web)
    with pytest.raises(BrainEndpointUnavailableError, match="unavailable"):
        _search()
    after_outage = len(brain_endpoint.requests)

    brain_endpoint.recover()
    clock.sleep(59)
    with pytest.raises(BrainEndpointUnavailableError, match="unavailable"):
        _search()
    while_open = len(brain_endpoint.requests)
    clock.sleep(2)

    assert (after_outage, while_open) == (1, 1)
    assert (_search(), _search()) == (FOUND, FOUND)
    assert outcomes == ["unavailable", "ok", "ok"]


def test_the_breaker_of_one_url_does_not_stop_another(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch, web: WebFake
) -> None:
    """A person who corrects the URL after an outage gets an answer at once."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_URL", "https://old.example.com/brain/mcp")
    with pytest.raises(BrainEndpointUnavailableError, match="unavailable"):
        _search()
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_URL", BRAIN_URL)
    brain_endpoint.answer("search", FOUND)

    assert _search() == FOUND


@pytest.mark.parametrize("held", ["not json", "[]", '{"state": "open", "opened_at": "never"}'])
def test_a_damaged_breaker_file_counts_as_closed(
    brain_endpoint: BrainEndpointFake, held: str
) -> None:
    """A state file that another program changed does not stop a call."""
    brain_endpoint.answer("search", FOUND)
    path = brain_client.state_file("breaker", BRAIN_URL)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(held, encoding="utf-8")

    assert _search() == FOUND


def test_a_server_that_never_answers_ends_at_the_limit_of_the_client(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The limit covers the whole call, also a server that takes the request and stays silent."""
    from devops_cli.http.entry import install_transport, remove_transport

    completed: list[bool] = []

    async def silent(_request: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(30)
        completed.append(True)
        raise AssertionError("the client waited longer than its limit")

    monkeypatch.setattr(brain_client, "DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS", 0.05)
    remove_transport()
    install_transport(lambda _level: httpx2.MockTransport(silent))

    with pytest.raises(BrainEndpointUnavailableError, match="unavailable"):
        _search()
    assert completed == []


def test_the_client_limit_is_longer_than_the_budget_of_the_server() -> None:
    """The server ends a slow read first, so a timeout of the client is a real outage."""
    from devops_cli.config.defaults import (
        DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS,
        DEFAULT_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS,
    )

    assert (
        DEFAULT_ROADMAP_BRAIN_CLIENT_TIMEOUT_SECONDS > DEFAULT_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS
    )


def test_a_store_that_is_down_behind_the_endpoint_does_not_open_the_breaker(
    brain_endpoint: BrainEndpointFake, outcomes: list[str]
) -> None:
    """The docs of a search still answer while the store is down, so the client goes on calling."""
    brain_endpoint.refuse_command("list", "The brain store failed HGETALL: ValkeyTimeoutError")
    brain_endpoint.answer("search", FOUND)

    with pytest.raises(BrainEndpointStoreError, match="store"):
        call_brain("brain_list", {"repo": REPO})

    assert _search() == FOUND
    assert outcomes == ["store_unavailable", "ok"]


def test_the_error_of_a_tool_reaches_the_caller(
    brain_endpoint: BrainEndpointFake, outcomes: list[str]
) -> None:
    """A command that fails on the server gives its own text, and no outage."""
    brain_endpoint.refuse_command("show", "The brain of acme/widgets holds no entry item:8.")

    with pytest.raises(BrainEndpointError) as caught:
        call_brain("brain_show", {"entry_id": "item:8", "repo": REPO})

    assert str(caught.value) == "The brain of acme/widgets holds no entry item:8."
    assert outcomes == ["error"]


@pytest.mark.parametrize(
    ("printed", "cause"),
    [
        ('{"records": [], "tier": "shared", "_meta": {"dropped": 3}}', "3 records are missing"),
        ("a text that is no JSON", "it is a text and no JSON"),
    ],
    ids=["dropped-records", "no-json"],
)
def test_a_cut_answer_is_an_error_and_no_outage(
    brain_endpoint: BrainEndpointFake,
    mcp_dispatcher: DispatcherFake,
    outcomes: list[str],
    printed: str,
    cause: str,
) -> None:
    """The endpoint answers, so the breaker stays closed and no local answer replaces the cut one
    (#11720)."""
    mcp_dispatcher.answer(printed, command=("brain", "list"))
    brain_endpoint.answer("search", FOUND)

    with pytest.raises(BrainEndpointError, match=f"is not complete: {cause}") as caught:
        call_brain("brain_list", {"repo": REPO})

    assert not isinstance(caught.value, BrainEndpointUnavailableError)
    assert _search() == FOUND
    assert outcomes == ["error", "ok"]


def test_a_request_that_is_too_large_is_an_error_and_no_outage(
    brain_endpoint: BrainEndpointFake,
) -> None:
    """A 413 is a fault of the call, so the breaker stays closed."""
    brain_endpoint.fail_with(413)
    with pytest.raises(BrainEndpointError, match="413") as caught:
        _search()
    brain_endpoint.recover()
    brain_endpoint.answer("search", FOUND)

    assert not isinstance(caught.value, BrainEndpointUnavailableError)
    assert _search() == FOUND


def test_a_newer_client_speaks_the_contract_of_an_older_server(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The server of contract 1 refuses contract 2 before the tool runs. The client then speaks 1, and
    the tool runs once."""
    monkeypatch.setattr(brain_client, "BRAIN_CONTRACT", 2)
    brain_endpoint.answer("search", FOUND)

    assert _search() == FOUND

    spoken = list(dict.fromkeys(r.headers["x-brain-contract"] for r in brain_endpoint.requests))
    assert (spoken, len(brain_endpoint.commands)) == (["2", "1"], 1)


def test_a_client_that_is_one_contract_older_answers_and_asks_for_an_upgrade(
    brain_endpoint: BrainEndpointFake,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A server of contract 2 with a higher record schema still answers contract 1. The client gives
    the answer and prints the upgrade message on standard error, so the JSON stays whole."""
    from devops_cli.ai.mcp import brain_endpoint as server

    monkeypatch.setattr(server, "BRAIN_CONTRACT", 2)
    monkeypatch.setattr(server, "SCHEMA", server.SCHEMA + 1)
    brain_endpoint.answer("search", FOUND)

    assert _search() == FOUND
    printed = capsys.readouterr()
    assert ("upgrade" in printed.err.lower(), printed.out) == (True, "")


@pytest.mark.parametrize("server_speaks", [4, 0])
def test_a_client_that_shares_no_contract_with_the_server_stops_with_the_older_side(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch, server_speaks: int
) -> None:
    """Two contracts apart, the call ends with the side that a person upgrades, and the tool does
    not run."""
    from devops_cli.ai.mcp import brain_endpoint as server

    monkeypatch.setattr(server, "BRAIN_CONTRACT", server_speaks)
    monkeypatch.setattr(brain_client, "BRAIN_CONTRACT", 2)

    older = "client" if server_speaks > 2 else "endpoint"
    with pytest.raises(BrainEndpointError, match=f"Upgrade the {older}"):
        _search()

    assert brain_endpoint.commands == []


def test_an_answer_with_no_contract_is_no_answer(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An answer that names no contract does not come from the brain endpoint."""
    from fastmcp.tools import ToolResult

    from devops_cli.ai.mcp import brain_endpoint as server

    monkeypatch.setattr(
        server, "with_contract", lambda result: (ToolResult(structured_content={"x": 1}), "ok")
    )
    brain_endpoint.answer("search", FOUND)

    with pytest.raises(BrainEndpointUnavailableError, match="unavailable"):
        _search()


def test_a_url_that_resolves_to_a_private_address_names_the_setting(
    brain_endpoint: BrainEndpointFake, dns: DnsFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The egress check refuses a private address while `ai.allow_private_network` is off. The error
    names that setting, and the refusal is no outage."""
    monkeypatch.setenv("DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK", "false")
    dns.answer_every_name("10.0.0.7")

    with pytest.raises(BrainEndpointRefusedError, match=r"ai\.allow_private_network"):
        _search()


_REQUEST_TEXT = f"Bearer {BRAIN_TOKEN} was sent with canary-query"


@pytest.mark.parametrize(
    "failure",
    [
        httpx2.ConnectError(_REQUEST_TEXT),
        ExceptionGroup(_REQUEST_TEXT, [httpx2.ReadError(_REQUEST_TEXT)]),
    ],
    ids=["http-error", "group"],
)
def test_an_error_of_the_library_leaves_nothing_of_the_request_in_the_error(
    brain_endpoint: BrainEndpointFake, failure: Exception
) -> None:
    """The text and the chain of a library error can hold the request with its headers. The error of
    the client names only the type, and it has no cause and shows no context, so a traceback prints
    neither the token nor an argument."""
    from devops_cli.http.entry import install_transport, remove_transport

    async def fail(_request: httpx2.Request) -> httpx2.Response:
        raise failure

    remove_transport()
    install_transport(lambda _level: httpx2.MockTransport(fail))

    with pytest.raises(BrainEndpointUnavailableError, match="unavailable") as caught:
        _search()

    error = caught.value
    printed = "".join(traceback.format_exception(error, chain=True))
    assert [t in str(error) for t in (BRAIN_TOKEN, "canary-query")] == [False, False]
    assert [t in printed for t in (BRAIN_TOKEN, "canary-query")] == [False, False]
    assert (error.__cause__, error.__suppress_context__) == (None, True)


def test_no_log_line_span_or_metric_holds_the_token_or_the_query(
    brain_endpoint: BrainEndpointFake, otlp: FakeCollector, caplog: pytest.LogCaptureFixture
) -> None:
    """One answer, one refusal and one outage leave neither the token nor the text of the query in a
    log line, a span or a metric."""
    brain_endpoint.answer("search", FOUND)
    with caplog.at_level(logging.INFO):
        _search()
        brain_endpoint.fail_with(401)
        with pytest.raises(BrainEndpointRefusedError, match="401"):
            _search()
        brain_endpoint.time_out()
        with pytest.raises(BrainEndpointUnavailableError, match="unavailable"):
            _search()

    seen = caplog.text + repr(otlp.spans) + repr(otlp.metrics) + repr(otlp.log_records)
    assert "devops_cli_brain_client_calls_total" in seen
    assert (BRAIN_TOKEN in seen, "canary-query" in seen) == (False, False)


@pytest.mark.parametrize(
    "url",
    [
        "http://brain.example.com/brain/mcp",
        "https://user:pass@brain.example.com/brain/mcp",
        "https://brain.example.com/brain/mcp?next=x",
        "ftp://brain.example.com/brain/mcp",
    ],
)
def test_the_setting_refuses_a_url_that_would_expose_the_token(url: str) -> None:
    """The bearer token goes to this URL, so it is HTTPS with no user and no query."""
    from pydantic import ValidationError

    from devops_cli.config.settings import RoadmapBrainConfig

    with pytest.raises(ValidationError, match=r"roadmap\.brain\.url|URL scheme"):
        RoadmapBrainConfig(url=url)


@pytest.mark.parametrize("url", ["http://127.0.0.1:8001/brain/mcp", "http://localhost:8001/x"])
def test_the_setting_takes_a_loopback_url_with_http(url: str) -> None:
    """A port-forward to the Service is the way in while the ingress is down."""
    from devops_cli.config.settings import RoadmapBrainConfig

    assert (RoadmapBrainConfig(url=url).url, RoadmapBrainConfig().url) == (url, None)
