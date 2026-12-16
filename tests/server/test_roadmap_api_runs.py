"""The routes of the run records of the Service Jobs (#4589, ADR 0029).

The records are written as the Service writes them, to the in-memory Valkey, and the routes read
them through the production `ValkeyReader`."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fakeredis import FakeServer, FakeValkey
from fastapi.testclient import TestClient

from devops_cli.config.settings import Settings
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.roadmap.run_record import record_run_start
from devops_cli.server.service import create_service_app
from devops_cli.valkey.cache import ValkeyCacheTier

NOW = datetime(2026, 12, 16, 12, 0, 0, tzinfo=UTC)
RUNS = "/api/v1/roadmap/runs"
TOKEN = "tok-cli-secret-value-003"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
GRAFANA = "https://grafana.example.com"


@pytest.fixture
def store(roadmap_state_valkey: ValkeyCacheTier, valkey_server: FakeServer) -> FakeValkey:
    return FakeValkey(server=valkey_server, decode_responses=True)


def _client(grafana: str | None = GRAFANA) -> TestClient:
    settings = Settings(
        grafana={"url": grafana},
        service={"preview": True, "repos": ["owner/name"], "api": {"tokens": {"cli": TOKEN}}},
    )
    return TestClient(create_service_app(settings=settings, webhook_secret="", clock=lambda: NOW))


def _record(
    uid: str,
    *,
    hours_ago: float,
    repo: str = "owner/name",
    row: ServiceRow = ServiceRow.STAGE,
    item: int | None = 42,
) -> datetime:
    started = NOW - timedelta(hours=hours_ago)
    record_run_start(
        uid,
        repo=RepoRef(repo),
        row=row,
        item=item,
        job=f"job-{uid}",
        deadline=3600,
        now=started,
    )
    return started


@pytest.fixture
def records(store: FakeValkey) -> None:
    _record("a", hours_ago=3)
    _record("b", hours_ago=1)
    _record("c", hours_ago=2, row=ServiceRow.FIX_CHECKS)
    _record("d", hours_ago=4, item=7)
    _record("e", hours_ago=5, repo="owner/other")


def _ids(body: dict[str, Any]) -> list[str]:
    return [run["run_id"] for run in body["runs"]]


def _list(client: TestClient, query: str = "") -> dict[str, Any]:
    response = client.get(f"{RUNS}{query}", headers=AUTH)
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", ["b", "c", "a", "d", "e"]),
        ("?repo=owner/name", ["b", "c", "a", "d"]),
        ("?repo=owner/name&item=42&row=stage", ["b", "a"]),
        ("?item=42", ["b", "c", "a", "e"]),
        ("?row=fix-checks", ["c"]),
        (f"?since={(NOW - timedelta(minutes=90)).isoformat().replace('+00:00', 'Z')}", ["b"]),
        ("?repo=owner/none", []),
    ],
)
def test_the_list_gives_the_matching_records_newest_first(
    records: None, query: str, expected: list[str]
) -> None:
    body = _list(_client(), query)

    assert (_ids(body), body["as_of"]) == (expected, NOW.isoformat())


def test_each_listed_record_names_its_repository(records: None) -> None:
    body = _list(_client())

    assert [run["repo"] for run in body["runs"]] == ["owner/name"] * 4 + ["owner/other"]


def test_the_next_link_keeps_the_filters_and_gives_the_next_page(records: None) -> None:
    client = _client()
    first = _list(client, "?repo=owner/name&item=42&row=stage&limit=1")

    second = client.get(first["links"]["next"], headers=AUTH).json()

    assert (_ids(first), _ids(second), second["cursor"]) == (["b"], ["a"], None)


def test_the_detail_route_gives_the_counts_of_one_record(store: FakeValkey) -> None:
    started = _record("8f3c", hours_ago=2)
    store.hset(
        "roadmap:v1:run:owner/name:8f3c",
        mapping={
            "ended_at": (NOW - timedelta(hours=1)).isoformat(),
            "state": "succeeded",
            "requests": "12",
            "input_tokens": "3400",
            "output_tokens": "560",
            "tool_calls": "7",
            "stop_reason": "staged",
            "limit": "",
        },
    )

    response = _client(grafana=None).get(f"{RUNS}/8f3c?repo=owner/name", headers=AUTH)

    assert response.status_code == 200
    assert response.json()["run"] == {
        "run_id": "8f3c",
        "repo": "owner/name",
        "job": "job-8f3c",
        "row": "stage",
        "item": 42,
        "started_at": started.isoformat(),
        "deadline_seconds": 3600,
        "ended_at": (NOW - timedelta(hours=1)).isoformat(),
        "state": "succeeded",
        "gone": False,
        "requests": 12,
        "input_tokens": 3400,
        "output_tokens": 560,
        "tool_calls": 7,
        "stop_reason": "staged",
        "limit": "",
        "links": {},
    }


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/unknown?repo=owner/name", 404),
        ("/*?repo=owner/name", 404),
        ("/8f3c?repo=owner/other", 404),
        ("/8f3c", 422),
        ("/8f3c?repo=not-a-repo", 422),
        ("?repo=not-a-repo", 422),
    ],
)
def test_an_unknown_run_or_a_bad_repository_is_refused(
    store: FakeValkey, path: str, status: int
) -> None:
    _record("8f3c", hours_ago=1)

    assert _client().get(f"{RUNS}{path}", headers=AUTH).status_code == status


@pytest.mark.parametrize("path", ["", "/8f3c?repo=owner/name"])
def test_a_run_route_with_no_valid_token_is_401(path: str) -> None:
    client = _client()

    refused = [
        client.get(f"{RUNS}{path}").status_code,
        client.get(f"{RUNS}{path}", headers={"Authorization": "Bearer other"}).status_code,
    ]

    assert refused == [401, 401]


def test_a_store_that_does_not_answer_gives_503(
    store: FakeValkey, valkey_server: FakeServer
) -> None:
    valkey_server.connected = False
    client = _client()

    codes = [
        client.get(f"{RUNS}{path}", headers=AUTH).status_code
        for path in ("", "/8f3c?repo=owner/name")
    ]

    assert codes == [503, 503]


def _pane(url: str) -> dict[str, Any]:
    parts = urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == f"{GRAFANA}/explore"
    (pane,) = json.loads(parse_qs(parts.query)["panes"][0]).values()
    found: dict[str, Any] = pane
    return found


@pytest.mark.parametrize("ended", [True, False])
def test_each_record_links_the_trace_and_the_log_of_its_job_in_its_time_window(
    store: FakeValkey, ended: bool
) -> None:
    started = _record("8f3c", hours_ago=2)
    end = NOW - timedelta(hours=1) if ended else NOW
    if ended:
        store.hset("roadmap:v1:run:owner/name:8f3c", "ended_at", end.isoformat())

    (run,) = _list(_client())["runs"]

    tempo, loki = _pane(run["links"]["tempo"]), _pane(run["links"]["loki"])
    window = {
        "from": str(int(started.timestamp() * 1000)),
        "to": str(int(end.timestamp() * 1000)),
    }
    assert (tempo["range"], loki["range"]) == (window, window)
    assert (tempo["datasource"], loki["datasource"]) == ("tempo", "loki")
    assert tempo["queries"][0]["query"] == '{ resource.service.instance.id = "job-8f3c" }'
    assert loki["queries"][0]["expr"] == (
        '{service_name="roadmap-stage"} | service_instance_id="job-8f3c"'
    )
