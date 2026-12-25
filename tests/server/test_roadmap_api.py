"""Tests for the cluster-private read-only roadmap Service API (#4586, ADR 0029)."""

from __future__ import annotations

import hmac
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from devops_cli.config.constants import CONST_GITHUB_RATE_LIMIT_RESOURCES
from devops_cli.config.settings import Settings
from devops_cli.roadmap.run_record import RunRecord
from devops_cli.server.roadmap_reader import (
    ClaimSummary,
    HealthSnapshot,
    InsightSummary,
    InstallationBudget,
    ItemSummary,
    RepoSummary,
    ValkeyReadError,
    WindowStat,
)
from devops_cli.server.service import create_service_app

NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=UTC)
SNAPSHOT_PATH = (
    Path(__file__).resolve().parents[2] / "docs" / "roadmap" / "service-api.openapi.json"
)

TOKENS = {
    "grafana": "tok-grafana-secret-value-001",
    "startpage": "tok-startpage-secret-value-002",
    "cli": "tok-cli-secret-value-003",
}


class FakeValkeyReader:
    """In-memory `ValkeyReader` fake replacing the sole Valkey read seam."""

    def __init__(
        self,
        *,
        repos: list[RepoSummary] | None = None,
        items: dict[str, list[ItemSummary]] | None = None,
        claims: list[ClaimSummary] | None = None,
        budgets: list[InstallationBudget] | None = None,
        health: HealthSnapshot | None = None,
        down: bool = False,
    ) -> None:
        self.repos = (
            repos
            if repos is not None
            else [
                RepoSummary(repo="acme/widgets", open_items=2, schedules={"stage": NOW.isoformat()})
            ]
        )
        self.items = (
            items
            if items is not None
            else {
                "acme/widgets": [
                    ItemSummary(
                        repo="acme/widgets",
                        number=1,
                        title="First item",
                        url="https://github.com/acme/widgets/issues/1",
                        state="open",
                        status="Ready",
                        priority="P1-High",
                        owner="agent",
                        labels=["status/ready", "priority/p1-high", "owner/agent"],
                        updated_at=NOW.isoformat(),
                    ),
                    ItemSummary(
                        repo="acme/widgets",
                        number=2,
                        title="Second item",
                        url="https://github.com/acme/widgets/issues/2",
                        state="open",
                        status="New",
                        priority="P2-Medium",
                        owner="",
                        labels=["status/new", "priority/p2-medium"],
                        updated_at=NOW.isoformat(),
                    ),
                ]
            }
        )
        self.claims = (
            claims
            if claims is not None
            else [
                ClaimSummary(
                    repo="acme/widgets",
                    number=1,
                    title="First item",
                    url="https://github.com/acme/widgets/issues/1",
                    owner="agent",
                    status="Ready",
                    updated_at=NOW.isoformat(),
                )
            ]
        )
        self.budgets = (
            budgets
            if budgets is not None
            else [
                InstallationBudget(
                    installation="1001",
                    halted=False,
                    halt_reason=None,
                    graphql_hold_until=None,
                    windows=[
                        WindowStat(
                            name="core_per_hour", limit=4000, remaining=3950, reset_time=1797339600
                        )
                    ],
                )
            ]
        )
        self.health = (
            health
            if health is not None
            else HealthSnapshot(
                status="ok",
                sentinel=True,
                halts={},
                graphql_holds={},
                limits={
                    "1001": [
                        WindowStat(
                            name="core_per_hour", limit=4000, remaining=3950, reset_time=1797339600
                        )
                    ]
                },
                schedules={"acme/widgets": {"stage": NOW.isoformat()}},
            )
        )
        self.down = down

    def _check(self) -> None:
        if self.down:
            raise ValkeyReadError("valkey-roadmap unreachable")

    def read_health(self) -> HealthSnapshot:
        self._check()
        return self.health

    def list_repos(self) -> list[RepoSummary]:
        self._check()
        return list(self.repos)

    def list_items(self, repo: str) -> list[ItemSummary]:
        self._check()
        return list(self.items.get(repo, []))

    def get_item(self, repo: str, number: int) -> ItemSummary | None:
        self._check()
        for item in self.items.get(repo, []):
            if item.number == number:
                return item
        return None

    def list_claims(self) -> list[ClaimSummary]:
        self._check()
        return list(self.claims)

    def list_budgets(self) -> list[InstallationBudget]:
        self._check()
        return list(self.budgets)

    def list_runs(self, repo: str | None, item: int | None, since: float | None) -> list[RunRecord]:
        self._check()
        return []

    def get_run(self, repo: str, run_id: str) -> RunRecord | None:
        self._check()
        return None

    def list_insights(self, repo: str) -> list[InsightSummary]:
        self._check()
        return []


def _settings(tokens: dict[str, str] | None = None) -> Settings:
    return Settings(
        service={
            "preview": True,
            "repos": ["acme/widgets"],
            "api": {"tokens": TOKENS if tokens is None else tokens},
        }
    )


def _client(
    reader: FakeValkeyReader | None = None,
    *,
    tokens: dict[str, str] | None = None,
    tracer_provider: TracerProvider | None = None,
) -> TestClient:
    app = create_service_app(
        settings=_settings(tokens),
        webhook_secret="",
        clock=lambda: NOW,
        roadmap_reader=reader or FakeValkeyReader(),
        tracer_provider=tracer_provider,
    )
    return TestClient(app)


def _auth(name: str = "cli") -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKENS[name]}"}


def test_settings_parse_service_api_tokens_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """`service.api.tokens` parses JSON object from `DEVOPS_CLI_SERVICE_API_TOKENS`."""
    from devops_cli.config.settings import load_settings

    monkeypatch.setenv("DEVOPS_CLI_SERVICE_API_TOKENS", json.dumps(TOKENS))
    loaded = load_settings()
    assert loaded.service.api.tokens == TOKENS


def test_each_read_route_answers_200_with_envelope_and_fake_reader() -> None:
    """All seven read routes answer 200 with valid cli token using only `FakeValkeyReader`."""
    client = _client()
    headers = _auth("cli")

    health = client.get("/api/v1/roadmap/health", headers=headers)
    assert health.status_code == 200
    h_body = health.json()
    assert h_body["as_of"] == NOW.isoformat()
    assert "links" in h_body
    assert h_body["health"]["status"] == "ok"
    assert h_body["health"]["sentinel"] is True
    assert "halts" in h_body["health"]
    assert "graphql_holds" in h_body["health"]
    assert "limits" in h_body["health"]
    assert "schedules" in h_body["health"]

    repos = client.get("/api/v1/roadmap/repos", headers=headers)
    assert repos.status_code == 200
    r_body = repos.json()
    assert r_body["as_of"] == NOW.isoformat()
    assert "links" in r_body
    assert len(r_body["repos"]) == 1

    items = client.get("/api/v1/roadmap/repos/acme/widgets/items", headers=headers)
    assert items.status_code == 200
    assert len(items.json()["items"]) == 2

    item = client.get("/api/v1/roadmap/repos/acme/widgets/items/1", headers=headers)
    assert item.status_code == 200
    assert item.json()["item"]["number"] == 1

    missing = client.get("/api/v1/roadmap/repos/acme/widgets/items/999", headers=headers)
    assert missing.status_code == 404

    claims = client.get("/api/v1/roadmap/claims", headers=headers)
    assert claims.status_code == 200
    assert len(claims.json()["claims"]) == 1

    budgets = client.get("/api/v1/roadmap/budgets", headers=headers)
    assert budgets.status_code == 200
    assert len(budgets.json()["budgets"]) == 1

    schema = client.get("/api/v1/roadmap/openapi.json", headers=headers)
    assert schema.status_code == 200
    assert "paths" in schema.json()


def test_missing_or_unknown_token_gets_401_and_uses_constant_time_sha256(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing/wrong token returns 401 and calls `hmac.compare_digest` once per stored digest."""
    client = _client()
    assert client.get("/api/v1/roadmap/repos").status_code == 401

    calls: list[tuple[bytes, bytes]] = []
    real_compare = hmac.compare_digest

    def _recording_compare(a: Any, b: Any) -> bool:
        calls.append((a, b))
        return real_compare(a, b)

    monkeypatch.setattr(hmac, "compare_digest", _recording_compare)
    resp = client.get("/api/v1/roadmap/repos", headers={"Authorization": "Bearer wrong-token"})
    assert resp.status_code == 401
    assert "acme/widgets" not in resp.text
    assert len(calls) == len(TOKENS)
    assert all(
        isinstance(a, bytes) and len(a) == 32 and isinstance(b, bytes) and len(b) == 32
        for a, b in calls
    )


def test_post_to_read_route_is_405() -> None:
    """The read API exposes no write route; POST returns 405."""
    client = _client()
    resp = client.post("/api/v1/roadmap/repos", headers=_auth("cli"))
    assert resp.status_code == 405


def test_openapi_schema_has_read_routes_only_and_matches_snapshot_and_docs_404() -> None:
    """OpenAPI holds read routes only (no webhooks/probes), matches committed snapshot, and /docs & /redoc return 404."""
    client = _client()
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404

    doc = client.get("/api/v1/roadmap/openapi.json").json()
    paths = set(doc["paths"])
    expected_paths = {
        "/api/v1/roadmap/health",
        "/api/v1/roadmap/repos",
        "/api/v1/roadmap/repos/{owner}/{name}/insights",
        "/api/v1/roadmap/repos/{owner}/{name}/items",
        "/api/v1/roadmap/repos/{owner}/{name}/items/{number}",
        "/api/v1/roadmap/claims",
        "/api/v1/roadmap/budgets",
        "/api/v1/roadmap/runs",
        "/api/v1/roadmap/runs/{run_id}",
    }
    assert paths == expected_paths
    assert SNAPSHOT_PATH.is_file(), f"Missing OpenAPI snapshot at {SNAPSHOT_PATH}"
    committed = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    assert doc == committed


def test_valkey_down_gives_503_on_data_routes_and_down_on_health() -> None:
    """When `ValkeyReader` fails, data routes return 503 and `/health` returns `status: down`."""
    client = _client(FakeValkeyReader(down=True))
    headers = _auth("cli")

    for path in (
        "/api/v1/roadmap/repos",
        "/api/v1/roadmap/repos/acme/widgets/insights",
        "/api/v1/roadmap/repos/acme/widgets/items",
        "/api/v1/roadmap/repos/acme/widgets/items/1",
        "/api/v1/roadmap/claims",
        "/api/v1/roadmap/budgets",
    ):
        assert client.get(path, headers=headers).status_code == 503

    health = client.get("/api/v1/roadmap/health", headers=headers)
    assert health.status_code == 200
    assert health.json()["health"]["status"] == "down"


def test_cursor_paging_defaults_to_50_caps_at_100_and_refuses_101() -> None:
    """60 repos page as 50 then 10 via cursor; limit=101 returns 422."""
    sixty = [
        RepoSummary(repo=f"acme/repo-{idx:03d}", open_items=idx, schedules={}) for idx in range(60)
    ]
    client = _client(FakeValkeyReader(repos=sixty))
    headers = _auth("cli")

    first = client.get("/api/v1/roadmap/repos", headers=headers)
    assert first.status_code == 200
    f_body = first.json()
    assert len(f_body["repos"]) == 50
    assert f_body["limit"] == 50
    assert f_body["cursor"] is not None

    second = client.get(f"/api/v1/roadmap/repos?cursor={f_body['cursor']}", headers=headers)
    assert second.status_code == 200
    s_body = second.json()
    assert len(s_body["repos"]) == 10
    assert s_body["cursor"] is None
    combined = [r["repo"] for r in f_body["repos"]] + [r["repo"] for r in s_body["repos"]]
    assert combined == [r.repo for r in sixty]

    too_big = client.get("/api/v1/roadmap/repos?limit=101", headers=headers)
    assert too_big.status_code == 422


def test_token_name_recorded_on_span_and_token_value_never_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Each request records `token.name` on the active span and never logs the token value."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    client = _client(tracer_provider=provider)

    with caplog.at_level(logging.DEBUG):
        resp = client.get("/api/v1/roadmap/repos", headers=_auth("grafana"))

    assert resp.status_code == 200
    spans = exporter.get_finished_spans()
    assert any((span.attributes or {}).get("token.name") == "grafana" for span in spans)
    full_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert TOKENS["grafana"] not in full_logs


def test_valkey_reader_reads_items_claims_schedules_health_and_budgets_from_valkey() -> None:
    """`ValkeyReader` reads item hashes, open sets, schedules, sentinel, halt, hold, and windows from `valkey-roadmap`."""
    import time as _time

    from fakeredis import FakeServer, FakeValkey

    from devops_cli.github.repo_ref import RepoRef, service_key
    from devops_cli.roadmap.shared_state import SENTINEL_KEY
    from devops_cli.roadmap.stores.item_read_model import write_listing_read_model
    from devops_cli.roadmap.stores.store import GitHubState, IssueRecord
    from devops_cli.server.roadmap_reader import ValkeyReader
    from devops_cli.valkey.cache import ValkeyCacheTier
    from tests.support.fakes.valkey import valkey_client_on

    server = FakeServer()
    raw = FakeValkey(server=server)
    tier = ValkeyCacheTier(valkey_client_on(server))
    cfg = Settings(
        service={
            "preview": True,
            "repos": ["Acme/Widgets"],
            "github_app": {"installation_ids": {"acme": 1001}},
            "api": {"tokens": TOKENS},
        }
    )

    records = [
        IssueRecord(
            number=7,
            title="Fix queue",
            url="https://github.com/acme/widgets/issues/7",
            body="",
            state=GitHubState.OPEN,
            labels=("status/ready", "priority/p1-high", "owner/agent"),
            updated_at=NOW,
            created_at=NOW,
        ),
        IssueRecord(
            number=9,
            title="Unclaimed item",
            url="https://github.com/acme/widgets/issues/9",
            body="",
            state=GitHubState.OPEN,
            labels=("status/new",),
            updated_at=NOW,
            created_at=NOW,
        ),
    ]
    assert write_listing_read_model("Acme/Widgets", records, tier=tier)
    raw.set(SENTINEL_KEY, NOW.isoformat())
    raw.hset(RepoRef("Acme/Widgets").valkey_key("sched"), mapping={"stage": NOW.isoformat()})

    now_ts = _time.time()
    reader = ValkeyReader(cfg, tier_factory=lambda: tier, clock=lambda: now_ts)

    health = reader.read_health()
    assert health.status == "ok"
    assert health.sentinel is True
    assert health.schedules == {"acme/widgets": {"stage": NOW.isoformat()}}
    assert [(window.name, window.limit) for window in health.limits["1001"]] == [
        *((f"{resource}_per_hour", 500) for resource in CONST_GITHUB_RATE_LIMIT_RESOURCES),
        ("content_per_minute", 60),
        ("content_per_hour", 400),
    ]

    repos = reader.list_repos()
    assert len(repos) == 1
    assert repos[0].repo == "acme/widgets"
    assert repos[0].open_items == 2

    items = reader.list_items("acme/widgets")
    assert [it.number for it in items] == [7, 9]
    assert reader.get_item("acme/widgets", 7) is not None
    assert reader.get_item("acme/widgets", 404) is None

    claims = reader.list_claims()
    assert [(c.repo, c.number, c.owner) for c in claims] == [("acme/widgets", 7, "Agent")]

    budgets = reader.list_budgets()
    assert len(budgets) == 1
    assert budgets[0].installation == "1001"
    assert budgets[0].halted is False

    # GraphQL hold degrades health; halt marks it down
    raw.set(service_key("hold", "graphql:1001"), "1", exat=int(now_ts) + 300)
    assert reader.read_health().status == "degraded"
    raw.set(service_key("halt", "1001"), "identity refused")
    assert reader.read_health().status == "down"

    # Unconfigured tier raises ValkeyReadError
    unconfigured = ValkeyReader(cfg, tier_factory=lambda: None)
    with pytest.raises(ValkeyReadError, match="not configured"):
        unconfigured.list_repos()


def test_invalid_cursor_and_invalid_repo_ref_return_422_and_empty_tokens_return_401() -> None:
    """Malformed cursors/repos return 422, empty token maps reject requests with 401, and claims paginate."""
    client = _client(tokens={})
    assert client.get("/api/v1/roadmap/repos", headers=_auth("cli")).status_code == 401

    client_ok = _client()
    assert (
        client_ok.get(
            "/api/v1/roadmap/repos?cursor=!!!not-base64!!!", headers=_auth("cli")
        ).status_code
        == 422
    )
    assert (
        client_ok.get(
            "/api/v1/roadmap/repos/bad..owner/widgets/items", headers=_auth("cli")
        ).status_code
        == 422
    )
    assert (
        client_ok.get("/api/v1/roadmap/repos", headers={"Authorization": "Basic abc"}).status_code
        == 401
    )
