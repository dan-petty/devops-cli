"""`devops roadmap service` reads the roadmap Service read API (#4595).

The HTTP edge is the `web` fake, `kubectl port-forward` is the process fake and the token is the
keyring fake, so no test reaches a Service or a cluster.
"""

from __future__ import annotations

import json
import signal
from typing import Any

import httpx2
import pytest
from click.testing import Result
from typer.testing import CliRunner

from devops_cli.ai.mcp.generator import generate_mcp_tools
from devops_cli.main import app
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import FakeChild, ProcessAnswer, ProcessCall, ProcessFake

runner = CliRunner(env={"COLUMNS": "250"})

_URL = "https://roadmap.example.test"
_API = "/api/v1/roadmap"
_REPO = "example-org/example-repo"
_TOKEN = "cli-token-value-0123456789"
_AS_OF = "2026-01-01T00:00:00+00:00"
_ITEM = {
    "repo": _REPO,
    "number": 4595,
    "title": "[bold]read[/bold] the state",
    "url": f"https://example.com/{_REPO}/issues/4595",
    "state": "open",
    "status": "Ready",
    "priority": "P2-Medium",
    "owner": "Agent",
}
_ANSWERS: dict[str, dict[str, Any]] = {
    "status": {
        "as_of": _AS_OF,
        "links": {"self": f"{_API}/health"},
        "health": {
            "status": "degraded",
            "sentinel": True,
            "halts": {"installation-7": "person stop"},
            "graphql_holds": {},
            "limits": {
                "installation-7": [
                    {"name": "requests-hour", "limit": 100, "remaining": 42, "reset_time": 0}
                ]
            },
            "schedules": {_REPO: {"stage": "2026-01-01T01:00:00+00:00"}},
        },
    },
    "items": {"as_of": _AS_OF, "links": {}, "items": [_ITEM], "cursor": None, "limit": 50},
    "item": {"as_of": _AS_OF, "links": {}, "item": _ITEM},
    "runs": {
        "as_of": _AS_OF,
        "links": {},
        "runs": [
            {
                "run_id": "uid-1",
                "repo": _REPO,
                "job": "runner-stage-1",
                "row": "stage",
                "item": 4595,
                "started_at": _AS_OF,
                "state": "succeeded",
                "requests": 7,
                "links": {},
            }
        ],
        "cursor": None,
        "limit": 50,
    },
    "budgets": {
        "as_of": _AS_OF,
        "links": {},
        "budgets": [{"installation": "installation-7", "halted": False, "windows": []}],
    },
}
_ARGS: dict[str, list[str]] = {
    "status": [],
    "items": ["--repo", _REPO],
    "item": ["4595", "--repo", _REPO],
    "runs": [],
    "budgets": [],
}
_PATHS: dict[str, str] = {
    "status": f"{_API}/health",
    "items": f"{_API}/repos/{_REPO}/items",
    "item": f"{_API}/repos/{_REPO}/items/4595",
    "runs": f"{_API}/runs",
    "budgets": f"{_API}/budgets",
}
_HEADERS: dict[str, tuple[str, ...]] = {
    "status": ("Status", "Sentinel", "Halts", "GraphQL holds", "Limits", "Schedules"),
    "items": ("Number", "Title", "State", "Status", "Priority", "Owner", "Updated"),
    "item": ("Field", "Value", "milestone", "sub_issues_completed", "blocked_by"),
    "runs": ("Repository", "Item", "Row", "State", "Started", "Ended", "Requests", "Job"),
    "budgets": ("Installation", "Halted", "Halt reason", "GraphQL hold until", "Windows"),
}


def _invoke(*args: str) -> Result:
    return runner.invoke(app, ["roadmap", "service", *args])


def _serve(web: Any, origin: str, command: str, body: Any = None) -> None:
    payload = _ANSWERS[command] if body is None else body

    def answer(request: httpx2.Request) -> httpx2.Response | None:
        if not str(request.url).startswith(f"{origin}{_PATHS[command]}"):
            return None
        return httpx2.Response(200, json=payload)

    web.serve(answer)


@pytest.fixture
def token(keyring_store: FakeKeyring) -> str:
    keyring_store.set_password("devops-cli", "roadmap_api_token_cli", _TOKEN)
    return _TOKEN


@pytest.fixture
def configured(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_API_URL", _URL)
    return _URL


@pytest.fixture
def unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEVOPS_CLI_SERVICE_API_URL", raising=False)


def test_the_help_lists_each_subcommand() -> None:
    result = _invoke("--help")

    assert result.exit_code == 0
    assert [name for name in _PATHS if f" {name} " not in result.stdout] == []


@pytest.mark.parametrize("command", list(_PATHS))
def test_json_prints_the_body_of_the_route(
    command: str, web: Any, process_fake: ProcessFake, token: str, configured: str
) -> None:
    _serve(web, configured, command)

    result = _invoke(command, *_ARGS[command], "--json")

    assert (result.exit_code, json.loads(result.stdout)) == (0, _ANSWERS[command])
    assert [(sent.method, sent.url.path, sent.url.host) for sent in web.sent] == [
        ("GET", _PATHS[command], "roadmap.example.test")
    ]
    assert web.sent[0].headers["authorization"] == f"Bearer {token}"
    assert process_fake.calls == []


@pytest.mark.parametrize("command", list(_PATHS))
def test_the_default_output_is_a_table_of_the_route_fields(
    command: str, web: Any, token: str, configured: str
) -> None:
    _serve(web, configured, command)

    result = _invoke(command, *_ARGS[command])

    assert result.exit_code == 0, result.output
    assert [header for header in _HEADERS[command] if header not in result.stdout] == []
    assert '"as_of"' not in result.stdout


@pytest.mark.parametrize(
    ("command", "values"),
    [
        ("status", ("degraded", "installation-7: person stop", "requests-hour 42/100")),
        ("items", ("4595", "[bold]read[/bold] the state", "P2-Medium")),
        ("item", ("[bold]read[/bold] the state", "Ready", "Agent")),
        ("runs", ("runner-stage-1", "succeeded", "stage", "7")),
        ("budgets", ("installation-7", "no")),
    ],
)
def test_the_table_holds_the_values_of_the_route_model(
    command: str, values: tuple[str, ...], web: Any, token: str, configured: str
) -> None:
    """A title that looks like console markup prints as it is."""
    _serve(web, configured, command)

    result = _invoke(command, *_ARGS[command])

    assert [value for value in values if value not in result.stdout] == []


@pytest.mark.parametrize(
    ("command", "args", "query"),
    [
        (
            "items",
            ["--repo", _REPO, "--limit", "2", "--cursor", "abc"],
            {"limit": "2", "cursor": "abc"},
        ),
        (
            "runs",
            [
                "--repo",
                _REPO,
                "--item",
                "4595",
                "--row",
                "stage",
                "--since",
                _AS_OF,
                "--limit",
                "3",
                "--cursor",
                "abc",
            ],
            {
                "repo": _REPO,
                "item": "4595",
                "row": "stage",
                "since": _AS_OF,
                "limit": "3",
                "cursor": "abc",
            },
        ),
    ],
)
def test_the_options_become_the_query_of_the_route(
    command: str,
    args: list[str],
    query: dict[str, str],
    web: Any,
    token: str,
    configured: str,
) -> None:
    _serve(web, configured, command)

    result = _invoke(command, *args, "--json")

    assert result.exit_code == 0, result.output
    assert dict(web.sent[0].url.params) == query


def test_a_next_page_prints_its_cursor(web: Any, token: str, configured: str) -> None:
    _serve(web, configured, "items", {**_ANSWERS["items"], "cursor": "next-page-key"})

    result = _invoke("items", "--repo", _REPO)

    assert "--cursor next-page-key" in result.stdout


@pytest.mark.parametrize(
    "body",
    [
        {"as_of": _AS_OF, "health": {"status": "ok"}},
        "<html>sign in</html>",
    ],
    ids=["missing-field", "not-json"],
)
def test_an_answer_that_does_not_fit_the_route_model_fails(
    body: Any, web: Any, token: str, configured: str
) -> None:
    text = body if isinstance(body, str) else json.dumps(body)
    web.answer(f"{configured}{_PATHS['status']}", 200, body=text)

    result = _invoke("status", "--json")

    assert result.exit_code == 1
    assert "validation error" in result.output
    assert result.stdout == ""


def test_a_refused_request_names_the_status(web: Any, token: str, configured: str) -> None:
    web.respond("GET", f"{configured}{_PATHS['status']}", 401, {"message": "Unauthorized"})

    result = _invoke("status")

    assert result.exit_code == 1
    assert "HTTP 401" in result.output
    assert token not in result.output


def test_a_stored_token_with_a_newline_is_sent_stripped(
    web: Any, keyring_store: FakeKeyring, configured: str
) -> None:
    """A token stored from a file can keep its newline. httpx refuses that header value and
    prints the value, so the getter strips it."""
    keyring_store.set_password("devops-cli", "roadmap_api_token_cli", f"{_TOKEN}\n")
    web.respond("GET", f"{configured}{_PATHS['status']}", 401, {"message": "Unauthorized"})

    result = _invoke("status")

    assert web.sent[0].headers["Authorization"] == f"Bearer {_TOKEN}"
    assert _TOKEN not in result.output


def test_no_token_sends_no_request(
    web: Any, process_fake: ProcessFake, keyring_store: FakeKeyring, unconfigured: None
) -> None:
    result = _invoke("status")

    assert result.exit_code == 1
    assert "service.api.cli_token" in result.output
    assert (web.sent, process_fake.calls) == ([], [])


def _is_forward(call: ProcessCall) -> bool:
    return list(call.argv[:2]) == ["kubectl", "port-forward"]


def test_without_a_url_the_command_forwards_the_service_and_stops_the_forward(
    web: Any, process_fake: ProcessFake, token: str, unconfigured: None
) -> None:
    child = FakeChild()
    process_fake.answer(_is_forward, ProcessAnswer(process=child))
    web.serve(
        lambda request: httpx2.Response(
            200, json=_ANSWERS["budgets"] if request.url.path == _PATHS["budgets"] else {}
        )
    )

    result = _invoke("budgets", "--json")

    assert (result.exit_code, json.loads(result.stdout)) == (0, _ANSWERS["budgets"])
    (forward,) = process_fake.calls
    argv = list(forward.argv)
    local_port = argv[3].partition(":")[0]
    assert argv == [
        "kubectl",
        "port-forward",
        "svc/roadmap-service",
        f"{local_port}:8000",
        "-n",
        "devops",
    ]
    assert child.signals == [signal.SIGTERM]
    local = f"http://127.0.0.1:{local_port}"
    assert [(str(sent.url), sent.headers.get("authorization")) for sent in web.sent] == [
        (f"{local}{_API}/openapi.json", None),
        (f"{local}{_PATHS['budgets']}", f"Bearer {token}"),
    ]


def test_a_failed_route_request_still_stops_the_forward(
    web: Any, process_fake: ProcessFake, token: str, unconfigured: None
) -> None:
    child = FakeChild()
    process_fake.answer(_is_forward, ProcessAnswer(process=child))
    web.serve(
        lambda request: httpx2.Response(401 if request.url.path == _PATHS["budgets"] else 200)
    )

    result = _invoke("budgets")

    assert result.exit_code == 1
    assert "HTTP 401" in result.output
    assert child.signals == [signal.SIGTERM]


@pytest.mark.parametrize(
    "answer",
    [ProcessAnswer(returncode=1), ProcessAnswer(side_effect=FileNotFoundError("kubectl"))],
    ids=["forward-ends", "no-kubectl"],
)
def test_no_url_and_no_forward_fails_and_names_the_setting(
    answer: ProcessAnswer,
    web: Any,
    process_fake: ProcessFake,
    token: str,
    unconfigured: None,
) -> None:
    process_fake.answer(_is_forward, answer)

    result = _invoke("status")

    assert result.exit_code == 1
    assert "service.api.url" in result.output
    assert web.sent == []


@pytest.mark.parametrize("command", list(_PATHS))
def test_dry_run_prints_the_request_and_sends_nothing(
    command: str,
    web: Any,
    process_fake: ProcessFake,
    keyring_store: FakeKeyring,
    token: str,
    configured: str,
) -> None:
    result = _invoke(command, *_ARGS[command], "--dry-run")

    assert result.exit_code == 0, result.output
    assert f"GET {configured}{_PATHS[command]}" in result.stdout
    assert "Authorization: Bearer ***" in result.stdout
    assert token not in result.output
    assert "port-forward" not in result.stdout
    assert (web.sent, process_fake.calls, keyring_store.reads) == ([], [], [])


def test_dry_run_without_a_url_prints_the_forward_first(
    web: Any, process_fake: ProcessFake, unconfigured: None
) -> None:
    result = runner.invoke(app, ["--dry-run", "roadmap", "service", "status"])

    assert result.exit_code == 0, result.output
    forward = result.stdout.index("kubectl port-forward svc/roadmap-service")
    assert forward < result.stdout.index(f"GET http://127.0.0.1:<local-port>{_PATHS['status']}")
    assert (web.sent, process_fake.calls) == ([], [])


class _ToolRecorder:
    """The part of a FastMCP server that `generate_mcp_tools` calls."""

    def __init__(self) -> None:
        self.read_only: dict[str, bool] = {}

    def tool(self, *, name: str, annotations: dict[str, bool], **_options: Any) -> Any:
        self.read_only[name] = annotations["readOnlyHint"]
        return lambda function: function


def test_the_mcp_server_lists_one_read_tool_for_each_subcommand() -> None:
    server = _ToolRecorder()

    generate_mcp_tools(server)  # type: ignore[arg-type]

    assert {
        name: read_only
        for name, read_only in server.read_only.items()
        if name.startswith("roadmap_service_")
    } == {f"roadmap_service_{command}": True for command in _PATHS}
