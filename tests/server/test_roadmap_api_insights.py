"""Tests for the read-only project insights API (#6599, Option A)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey
from fastapi.testclient import TestClient

from devops_cli.config.settings import Settings
from devops_cli.roadmap.brain_weekly import public_insights_key
from devops_cli.server.roadmap_reader import ValkeyReader, ValkeyReadError
from devops_cli.server.service import create_service_app
from devops_cli.valkey.cache import ValkeyCacheTier

NOW = datetime(2026, 12, 22, 12, 0, 0, tzinfo=UTC)
REPO = "acme/widgets"
INSIGHTS_PATH = f"/api/v1/roadmap/repos/{REPO}/insights"
TOKEN = "tok-grafana-secret-value-001"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
EXPECTED_FIELDS = {"id", "title", "kind", "score", "state", "member_count", "issue_link"}


@pytest.fixture
def store(roadmap_state_valkey: ValkeyCacheTier, valkey_server: FakeServer) -> FakeValkey:
    return FakeValkey(server=valkey_server, decode_responses=True)


def _client(reader: Any = None) -> TestClient:
    settings = Settings(
        service={"preview": True, "repos": [REPO], "api": {"tokens": {"grafana": TOKEN}}},
    )
    return TestClient(
        create_service_app(
            settings=settings,
            webhook_secret="",
            roadmap_reader=reader,
            clock=lambda: NOW,
        )
    )


def _insight(idx: int, *, score: float) -> dict[str, Any]:
    """One insight as the read route serves it from the public insights hash."""
    return {
        "id": f"ins-{idx:03d}",
        "title": f"Insight {idx}",
        "kind": "insight",
        "score": score,
        "state": "active",
        "member_count": 2,
        "issue_link": f"https://github.com/{REPO}/issues/{idx + 1}",
    }


def _write_public(store: FakeValkey, entries: list[dict[str, Any]]) -> None:
    """Write the insights into the public insights hash directly."""
    key = public_insights_key(REPO)
    for entry in entries:
        store.hset(key, entry["id"], json.dumps(entry, sort_keys=True))


def test_public_insights_route_pages_25_entries_in_score_order(store: FakeValkey) -> None:
    """25 insights return as 20 then 5 in descending score (id tie-break) (#6599)."""
    entries = [_insight(idx, score=float(idx // 2)) for idx in range(25)]
    _write_public(store, entries)

    proj_key = public_insights_key(REPO)
    assert proj_key == f"roadmap:v1:brain-insight-public:{REPO}"
    assert "brain-insights" not in proj_key

    client = _client()
    first = client.get(f"{INSIGHTS_PATH}?limit=20", headers=AUTH)
    assert first.status_code == 200
    f_body = first.json()
    assert f_body["as_of"] == NOW.isoformat()
    assert "self" in f_body["links"]
    assert "next" in f_body["links"]
    assert len(f_body["insights"]) == 20

    for ins in f_body["insights"]:
        assert set(ins.keys()) == EXPECTED_FIELDS
        assert ins["member_count"] == 2
        assert ins["id"].startswith("ins-0")

    expected_order = sorted(entries, key=lambda e: (-float(e["score"]), e["id"]))
    assert [ins["id"] for ins in f_body["insights"]] == [e["id"] for e in expected_order[:20]]

    second = client.get(f_body["links"]["next"], headers=AUTH)
    assert second.status_code == 200
    s_body = second.json()
    assert len(s_body["insights"]) == 5
    assert s_body["cursor"] is None
    assert [ins["id"] for ins in s_body["insights"]] == [e["id"] for e in expected_order[20:]]
    assert set(i["id"] for i in f_body["insights"]).isdisjoint(i["id"] for i in s_body["insights"])


def test_public_insights_uses_shared_default_and_cap_paging(store: FakeValkey) -> None:
    """No limit defaults to 50, limit=100 caps at 100, and limit=101 returns 422 (#6599)."""
    entries = [_insight(idx, score=float(idx)) for idx in range(105)]
    _write_public(store, entries)

    client = _client()
    default_page = client.get(INSIGHTS_PATH, headers=AUTH)
    assert default_page.status_code == 200
    assert len(default_page.json()["insights"]) == 50
    assert "next" in default_page.json()["links"]

    capped_page = client.get(f"{INSIGHTS_PATH}?limit=100", headers=AUTH)
    assert capped_page.status_code == 200
    assert len(capped_page.json()["insights"]) == 100
    assert "next" in capped_page.json()["links"]

    too_big = client.get(f"{INSIGHTS_PATH}?limit=101", headers=AUTH)
    assert too_big.status_code == 422


def test_public_insights_returns_503_when_valkey_is_down() -> None:
    """When Valkey fails, the insights route answers 503 with no insight and no Retry-After."""

    class _DownReader(ValkeyReader):
        def list_insights(self, repo: str) -> list[Any]:
            raise ValkeyReadError("valkey-roadmap down")

    settings = Settings(service={"repos": [REPO], "api": {"tokens": {"grafana": TOKEN}}})
    client = _client(_DownReader(settings))
    resp = client.get(INSIGHTS_PATH, headers=AUTH)
    assert resp.status_code == 503
    assert "insights" not in resp.json()
    assert "retry-after" not in {k.lower() for k in resp.headers}


def test_openapi_lists_insights_route_with_limit_and_cursor() -> None:
    """OpenAPI documents GET /api/v1/roadmap/repos/{owner}/{name}/insights with limit & cursor."""
    client = _client()
    doc = client.get("/api/v1/roadmap/openapi.json").json()
    assert INSIGHTS_PATH.replace(REPO, "{owner}/{name}") in doc["paths"]
    op = doc["paths"]["/api/v1/roadmap/repos/{owner}/{name}/insights"]["get"]
    params = {p["name"] for p in op["parameters"]}
    assert {"owner", "name", "limit", "cursor"}.issubset(params)


def test_public_insights_reader_edge_cases(store: FakeValkey) -> None:
    """Cover malformed hash values and Valkey execution errors (#6599)."""
    from devops_cli.exceptions.valkey import ValkeyError

    proj_key = public_insights_key(REPO)
    store.hset(proj_key, "bad-json", "{not-json")
    store.hset(proj_key, "not-dict", '["a", "b"]')
    store.hset(
        proj_key,
        "bad-nums",
        json.dumps({"id": "bad-nums", "title": "Bad nums", "score": "x", "member_count": "y"}),
    )

    resp = _client().get(INSIGHTS_PATH, headers=AUTH)
    assert resp.status_code == 200
    assert resp.json()["insights"] == [
        {
            "id": "bad-nums",
            "title": "Bad nums",
            "kind": "insight",
            "score": 0.0,
            "state": "",
            "member_count": 0,
            "issue_link": "",
        }
    ]

    class _BoomClient:
        def execute(self, *_args: object) -> object:
            raise ValkeyError("boom")

    class _BoomTier:
        client = _BoomClient()

    settings = Settings(service={"repos": [REPO], "api": {"tokens": {"grafana": TOKEN}}})
    reader = ValkeyReader(settings, tier_factory=lambda: _BoomTier())  # type: ignore[arg-type,return-value]
    with pytest.raises(ValkeyReadError, match="boom"):
        reader.list_insights(REPO)
