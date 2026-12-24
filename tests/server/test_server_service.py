"""Unit tests for service mode, webhook verification, and each repository's lane queues."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import io
import json
import logging
import queue
import sys
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any

import pytest
from fakeredis import FakeServer
from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families
from pydantic import ValidationError, create_model

from devops_cli.config.constants import (
    CONST_GH_RATE_LIMIT_CLOCK_SKEW_BOUND_SECONDS,
    CONST_GH_WEBHOOK_DELIVERY_HEADER,
    CONST_GH_WEBHOOK_EVENT_HEADER,
    CONST_GH_WEBHOOK_SIGNATURE_HEADER,
    CONST_GRAPHQL_REFUSAL_RESET_KEY,
    CONST_MAX_ERROR_DETAIL_LENGTH,
    CONST_ROADMAP_WEBHOOK_EVENTS,
    CONST_SERVICE_LANE_DEFAULT,
    CONST_SERVICE_MAX_BODY_BYTES,
    CONST_SERVICE_METRIC_JOB_SECONDS,
    CONST_SERVICE_METRIC_JOBS,
    CONST_SERVICE_METRIC_TRIGGERS,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERIES,
    CONST_SERVICE_SOURCE_WEBHOOK,
    WebhookProviderName,
)
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig, Settings
from devops_cli.exceptions.git import GitHubRateLimitError
from devops_cli.github.project_read import GraphQLBudget, require_budget
from devops_cli.roadmap.run import DEFAULT_DUE_TABLE
from devops_cli.roadmap.shared_state import RequestLimits, RequestWindows, SharedState
from devops_cli.server.json_logs import JsonLogFormatter
from devops_cli.server.routes.webhooks import (
    HmacSha256,
    WebhookConsumer,
    invalid_payload_detail,
    service_consumers,
)
from devops_cli.server.service import (
    IdleRepos,
    PauseReader,
    ServiceManager,
    TriggerBatch,
    create_service_app,
)
from devops_cli.telemetry.exporter import OtlpSignal
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.telemetry.repo_context import RepoContextFilter
from devops_cli.telemetry.tracer import (
    get_tracer,
    reset_tracer,
)
from tests.support.fakes.otlp import decode_export
from tests.support.fakes.valkey import valkey_client_on
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS

LANE = CONST_SERVICE_LANE_DEFAULT
"""The one lane of the tests that run one job per repository."""

pytestmark = pytest.mark.usefixtures("keyring_store")


@pytest.fixture(autouse=True)
def _stub_sweep_submit(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Keep webhook tests offline from the Kubernetes API when submitting sweep hints (#4574)."""
    submitted: list[str] = []
    monkeypatch.setattr(
        "devops_cli.roadmap.sweep.submit_sweep_workflow",
        lambda repo, **_: submitted.append(repo),
    )
    return submitted


def _sign(payload: bytes, secret: str) -> str:
    """Generate X-Hub-Signature-256 header value for given payload and secret."""
    digest = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _make_settings(
    repos: list[str] | None = None,
    app_slug: str | None = "bot-account",
    poll_interval: int = 300,
    lanes: dict[str, list[str]] | None = None,
    idle_interval: int = 600,
) -> Settings:
    """Helper creating Settings with configured ServiceConfig; the App's bot is `<slug>[bot]`.
    `lanes` is the setting `service.lanes`."""
    target_repos = repos or ["example-org/repo1", "example-org/repo2"]
    owners = {repo.partition("/")[0].casefold(): 42 for repo in target_repos}
    service_conf = ServiceConfig(
        repos=target_repos,
        github_app=GitHubAppConfig(app_id=1001, installation_ids=owners, slug=app_slug),
        poll_interval_seconds=poll_interval,
        poll_interval_idle_seconds=idle_interval,
        lanes=lanes or {},
    )
    return Settings(service=service_conf)


@pytest.fixture(autouse=True)
def _reset_metrics() -> None:
    """Reset global metrics registry and tracer before each test."""
    GLOBAL_METRICS.reset()
    reset_tracer()
    yield
    reset_tracer()


def test_hmac_sha256_verifier_checks_the_header_digest_against_the_app_secret() -> None:
    """The verifier accepts only the digest of the body under the App secret, compared
    in constant time."""
    verifier = HmacSha256(header=CONST_GH_WEBHOOK_SIGNATURE_HEADER, prefix="sha256=")
    payload = b'{"hello":"world"}'
    secret = "test-secret-key"
    sig = _sign(payload, secret)

    checks = (
        verifier.verify(payload, sig, secret),
        verifier.verify(payload, "sha256=invalidhash", secret),
        verifier.verify(payload, "invalid_format", secret),
        verifier.verify(payload, sig, ""),
        verifier.verify(payload, sig, "other-secret"),
        verifier.verify(payload, None, secret),
        verifier.verify(payload, "sha256=\u00e9", secret),
    )

    assert checks == (True, False, False, False, False, False, False)


def test_webhook_authentication_rejections(caplog: pytest.LogCaptureFixture) -> None:
    """Test 401 signature rejections and empty secret refusal."""
    settings = _make_settings(repos=["example-org/repo1", "example-org/repo2"])

    app = create_service_app(settings=settings, webhook_secret="secret-1")

    with TestClient(app) as client:
        payload = json.dumps(
            {
                "repository": {"full_name": "example-org/repo1"},
                "action": "opened",
            }
        ).encode("utf-8")
        base_headers = {
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: "deliv-auth",
        }

        # 1. Missing signature -> 401
        res_missing = client.post("/webhooks/github", content=payload, headers=base_headers)
        # 2. Wrong signature -> 401
        h_wrong = dict(base_headers, **{CONST_GH_WEBHOOK_SIGNATURE_HEADER: "sha256=badhash"})
        res_wrong = client.post("/webhooks/github", content=payload, headers=h_wrong)
        # 3. Signed with another secret -> 401 (no payload parse)
        h_other = dict(
            base_headers, **{CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload, "secret-2")}
        )
        res_other = client.post("/webhooks/github", content=payload, headers=h_other)

    with caplog.at_level(logging.WARNING):
        unconfigured = create_service_app(settings=settings, webhook_secret="")
    with TestClient(unconfigured) as client_empty:
        h_empty = dict(
            base_headers, **{CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload, "secret-1")}
        )
        res_nosecret = client_empty.post("/webhooks/github", content=payload, headers=h_empty)

    assert (
        res_missing.status_code,
        res_wrong.status_code,
        res_other.status_code,
        res_nosecret.status_code,
        any("webhook secret" in rec.message.lower() for rec in caplog.records),
    ) == (401, 401, 401, 401, True)


def test_an_event_of_an_unmanaged_repository_is_acknowledged_and_starts_nothing() -> None:
    """GitHub keeps an answer that is not 2xx as a failed delivery, and the row `redeliver` then
    asks for the same event again (#11242). The event counts as rejected, so the alert
    `RoadmapServiceWebhookEventMissing` does not take it for an event of a managed repository."""
    received: list[tuple[str, str, str]] = []
    app = create_service_app(
        settings=_make_settings(repos=[REPO_A]),
        webhook_secret="secret-1",
        consumers=[_recording_consumer(frozenset({"issues"}), received)],
    )
    unmanaged = _event_payload() | {"repository": {"full_name": "example-org/unmanaged"}}

    with TestClient(app) as client:
        signed = _github_post(client, "issues", unmanaged, "unmanaged-1")
        counted = _delivery_series(client)
        forged = _github_post(client, "issues", unmanaged, "unmanaged-2", secret="secret-2")

    assert (signed.status_code, signed.json(), received) == (
        200,
        {"status": "unmanaged_repository"},
        [],
    )
    assert counted == {("github", "issues", "rejected"): 1.0}
    assert forged.status_code == 401


def test_an_unmanaged_repository_record_names_the_repository_only_after_a_valid_signature(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A dropped delivery of an unmanaged repository names its repository in the record, with the
    event and the delivery id. The answer keeps no repository name. An invalid or absent signature
    writes no repository name from the payload."""
    app = create_service_app(settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1")
    unmanaged = _event_payload() | {"repository": {"full_name": "example-org/unmanaged"}}
    formatter = JsonLogFormatter()

    with caplog.at_level(logging.INFO, logger=ROUTER_LOGGER), TestClient(app) as client:
        signed = _github_post(client, "issues", unmanaged, "unmanaged-record-1")
        records = [record for record in caplog.records if record.name == ROUTER_LOGGER]
        written = [json.loads(formatter.format(record)) for record in records]

        caplog.clear()
        forged = _github_post(client, "issues", unmanaged, "unmanaged-record-2", secret="secret-2")
        body = json.dumps(unmanaged).encode("utf-8")
        unsigned = client.post(
            "/webhooks/github",
            content=body,
            headers={
                "Content-Type": "application/json",
                CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
                CONST_GH_WEBHOOK_DELIVERY_HEADER: "unmanaged-record-3",
            },
        )
        unsigned_lines = [formatter.format(record) for record in caplog.records]
        unsigned_repos = [
            getattr(record, "repo", None)
            for record in caplog.records
            if record.name == ROUTER_LOGGER
        ]

    assert (signed.status_code, signed.json(), "example-org/unmanaged" in signed.text) == (
        200,
        {"status": "unmanaged_repository"},
        False,
    )
    assert len(written) == 1
    assert {key: written[0].get(key) for key in ("repo", "event", "delivery", "outcome")} == {
        "repo": "example-org/unmanaged",
        "event": "issues",
        "delivery": "unmanaged-record-1",
        "outcome": "rejected",
    }
    assert (forged.status_code, unsigned.status_code) == (401, 401)
    assert [line for line in unsigned_lines if "example-org/unmanaged" in line] == []
    assert unsigned_repos == [None, None]


def test_app_level_webhook_events_without_repository() -> None:
    """Validly signed ping and installation events without repository return 200 and start no round."""
    settings = _make_settings(repos=["example-org/repo1"])
    received_batches: list[TriggerBatch] = []

    def _record_webhook_batch(batch: TriggerBatch) -> None:
        if ("poll", "", "") in batch.counts and len(batch.counts) == 1:
            return
        received_batches.append(batch)

    app = create_service_app(
        jobs={LANE: _record_webhook_batch}, settings=settings, webhook_secret="secret-1"
    )

    with TestClient(app) as client:
        ping_body = json.dumps({"zen": "Keep it logically awesome."}).encode("utf-8")
        ping_res = client.post(
            "/webhooks/github",
            content=ping_body,
            headers={
                "Content-Type": "application/json",
                CONST_GH_WEBHOOK_EVENT_HEADER: "ping",
                CONST_GH_WEBHOOK_DELIVERY_HEADER: "app-ping-1",
                CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(ping_body, "secret-1"),
            },
        )
        install_body = json.dumps({"action": "created", "sender": {"login": "octocat"}}).encode(
            "utf-8"
        )
        install_res = client.post(
            "/webhooks/github",
            content=install_body,
            headers={
                "Content-Type": "application/json",
                CONST_GH_WEBHOOK_EVENT_HEADER: "installation",
                CONST_GH_WEBHOOK_DELIVERY_HEADER: "app-install-1",
                CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(install_body, "secret-1"),
            },
        )

    assert (
        ping_res.status_code,
        ping_res.json(),
        install_res.status_code,
        install_res.json(),
        received_batches,
    ) == (200, {"status": "pong"}, 200, {"status": "no_subscriber"}, [])


def test_webhook_duplicate_and_ignored_deliveries() -> None:
    """Test 200 responses for duplicate deliveries, ping events, and the App bot's own writes."""
    settings = _make_settings(repos=["example-org/repo1"], app_slug="bot-account")
    webhook_secret = "secret-1"
    received_batches: list[TriggerBatch] = []

    app = create_service_app(
        jobs={LANE: received_batches.append}, settings=settings, webhook_secret=webhook_secret
    )

    with TestClient(app) as client:
        # Normal delivery
        payload = json.dumps(
            {
                "repository": {"full_name": "example-org/repo1"},
                "action": "opened",
                "sender": {"login": "human-user"},
            }
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: "dup-delivery-id",
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload, "secret-1"),
        }
        res_initial = client.post("/webhooks/github", content=payload, headers=headers)
        # Duplicate replay of same delivery id
        res_dup = client.post("/webhooks/github", content=payload, headers=headers)

        # Ping event
        ping_headers = dict(
            headers,
            **{
                CONST_GH_WEBHOOK_EVENT_HEADER: "ping",
                CONST_GH_WEBHOOK_DELIVERY_HEADER: "ping-delivery-id",
            },
        )
        res_ping = client.post("/webhooks/github", content=payload, headers=ping_headers)

        # The App's own bot (case-insensitive check)
        bot_payload = json.dumps(
            {
                "repository": {"full_name": "example-org/repo1"},
                "action": "opened",
                "sender": {"login": "BOT-ACCOUNT[bot]"},
            }
        ).encode("utf-8")
        bot_headers = {
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: "bot-delivery-id",
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(bot_payload, "secret-1"),
        }
        res_bot = client.post("/webhooks/github", content=bot_payload, headers=bot_headers)

        assert (
            res_initial.status_code,
            res_dup.status_code,
            res_dup.json()["status"],
            res_ping.status_code,
            res_ping.json()["status"],
            res_bot.status_code,
            res_bot.json()["status"],
        ) == (202, 200, "duplicate", 200, "pong", 200, "ignored_own_write")


def test_webhook_router_marks_delivery_per_consumer_and_answers_500_when_consumer_raises() -> None:
    """When one of two consumers raises, both run, response is 500, and retry skips the winner (#4560)."""
    settings = _make_settings(repos=["example-org/repo1"], app_slug="bot-account")
    webhook_secret = "secret-1"
    first_calls: list[str] = []
    second_calls: list[str] = []
    should_fail = True

    def deliver_first(repo: str, event: str, action: str) -> None:
        first_calls.append(f"{repo}:{event}:{action}")
        if should_fail:
            raise RuntimeError("boom")

    def deliver_second(repo: str, event: str, action: str) -> None:
        second_calls.append(f"{repo}:{event}:{action}")

    consumers = (
        WebhookConsumer(
            name="first",
            provider=WebhookProviderName.GITHUB,
            events=frozenset({"issues"}),
            deliver=deliver_first,
        ),
        WebhookConsumer(
            name="second",
            provider=WebhookProviderName.GITHUB,
            events=frozenset({"issues"}),
            deliver=deliver_second,
        ),
    )
    app = create_service_app(
        jobs={},
        settings=settings,
        webhook_secret=webhook_secret,
        consumers=consumers,
    )
    payload = json.dumps(
        {
            "repository": {"full_name": "example-org/repo1"},
            "action": "opened",
            "sender": {"login": "human-user"},
        }
    ).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
        CONST_GH_WEBHOOK_DELIVERY_HEADER: "per-consumer-delivery-id",
        CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload, webhook_secret),
    }

    with TestClient(app) as client:
        first_res = client.post("/webhooks/github", content=payload, headers=headers)
        should_fail = False
        retry_res = client.post("/webhooks/github", content=payload, headers=headers)
        dup_res = client.post("/webhooks/github", content=payload, headers=headers)

    assert (
        first_res.status_code,
        retry_res.status_code,
        dup_res.status_code,
        dup_res.json()["status"],
        len(first_calls),
        len(second_calls),
    ) == (500, 202, 200, "duplicate", 2, 1)


def test_webhook_payload_size_and_bad_request() -> None:
    """Test 413 for oversized payloads, 415 for invalid content type, and 400 for bad headers/body."""
    settings = _make_settings(repos=["example-org/repo1"])
    webhook_secret = "secret-1"
    app = create_service_app(settings=settings, webhook_secret=webhook_secret)

    with TestClient(app) as client:
        base_headers = {
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: "size-deliv",
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: "sha256=dummy",
        }

        # 413 via Content-Length header
        res_413_header = client.post(
            "/webhooks/github",
            content=b"{}",
            headers=dict(base_headers, **{"Content-Length": str(26 * 1024 * 1024)}),
        )
        # 415 for non-json
        res_415 = client.post(
            "/webhooks/github",
            content=b"not json",
            headers=dict(base_headers, **{"Content-Type": "text/plain"}),
        )
        # 400 for missing event header
        h_no_event = dict(base_headers)
        del h_no_event[CONST_GH_WEBHOOK_EVENT_HEADER]
        res_400_no_event = client.post("/webhooks/github", content=b"{}", headers=h_no_event)

        # 400 for invalid JSON body with valid signature
        invalid_body = b"not a json object"
        h_valid_sig = dict(
            base_headers,
            **{
                CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(invalid_body, "secret-1"),
            },
        )
        res_400_bad_json = client.post(
            "/webhooks/github", content=invalid_body, headers=h_valid_sig
        )

        assert (
            res_413_header.status_code,
            res_415.status_code,
            res_400_no_event.status_code,
            res_400_bad_json.status_code,
        ) == (413, 415, 400, 400)


def test_service_app_strict_routes() -> None:
    """Test that only the service routes are served: the probes, the metrics, one webhook
    route for each declared provider, and the read-only roadmap API routes (#4586). Any other
    route, and a provider nothing declares, is 404."""
    settings = _make_settings(repos=["example-org/repo1"])
    webhook_secret = "secret-1"
    app = create_service_app(settings=settings, webhook_secret=webhook_secret)
    served: set[str] = set()
    for route in app.routes:
        if hasattr(route, "original_router"):
            served.update(getattr(sub, "path", "") for sub in route.original_router.routes)
        elif hasattr(route, "path"):
            served.add(route.path)
    schema_paths = set(app.openapi()["paths"])

    with TestClient(app) as client:
        res_root = client.get("/")
        res_docs = client.get("/docs")
        res_cfg = client.get("/api/v1/config")
        res_ready = client.get("/readyz")
        res_health = client.get("/healthz")
        res_metrics = client.get("/metrics")
        res_undeclared = _github_post(
            client, "issues", _event_payload(), "undeclared-1", route="gitlab"
        )

        expected_api = {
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
        assert (
            served,
            schema_paths,
            res_root.status_code,
            res_docs.status_code,
            res_cfg.status_code,
            res_ready.status_code,
            res_health.status_code,
            res_metrics.status_code,
            res_undeclared.status_code,
        ) == (
            {
                "/readyz",
                "/healthz",
                "/metrics",
                "/api/v1/roadmap/openapi.json",
                *(f"/webhooks/{name}" for name in WebhookProviderName),
                *expected_api,
            },
            expected_api,
            404,
            404,
            404,
            200,
            200,
            200,
            404,
        )


def test_prometheus_metrics_export() -> None:
    """Test GET /metrics output contains all required service metric families."""
    settings = _make_settings(repos=["example-org/repo1"])
    webhook_secret = "secret-1"
    app = create_service_app(settings=settings, webhook_secret=webhook_secret)

    with TestClient(app) as client:
        payload = json.dumps(
            {"repository": {"full_name": "example-org/repo1"}, "action": "test"}
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: "metric-deliv",
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload, "secret-1"),
        }
        client.post("/webhooks/github", content=payload, headers=headers)
        # The delivery's round has run once every worker is idle, not after a fixed pause.
        workers = app.state.service_manager.workers.values()
        assert all(worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS) for worker in workers)

        res = client.get("/metrics")
        assert (res.status_code, res.headers["content-type"].startswith("text/plain")) == (
            200,
            True,
        )
        body = res.text
        assert (
            CONST_SERVICE_METRIC_WEBHOOK_DELIVERIES in body,
            CONST_SERVICE_METRIC_TRIGGERS in body,
            CONST_SERVICE_METRIC_JOBS in body,
            CONST_SERVICE_METRIC_JOB_SECONDS in body,
        ) == (True, True, True, True)


def test_json_log_formatter_zero_leakage() -> None:
    """Test JsonLogFormatter emits valid single-line JSON without secret/signature leakage."""
    formatter = JsonLogFormatter()
    try:
        raise RuntimeError("Service exception with key gcp_abcdefghijklmnopqrstuvwxyz")
    except RuntimeError:
        exc_info = sys.exc_info()

    record = logging.LogRecord(
        name="test_logger",
        level=logging.INFO,
        pathname="service.py",
        lineno=42,
        msg="Service delivery failed with token glpat-abcdefghijklmnopqrstuvwxyz",
        args=(),
        exc_info=exc_info,
    )
    record.repo = "example-org/repo1"
    record.source = "webhook"
    record.event = "issues"
    record.action = "opened"
    record.delivery = "deliv-xyz"
    record.outcome = "accepted"
    record.duration_s = 0.045
    record.result = "success"
    record.lane = "model"
    # Unallowed/secret fields that must never appear in log output:
    record.secret = "SUPER_SECRET_KEY"
    record.signature = "sha256=abcdef123456"

    line = formatter.format(record)
    assert "\n" not in line
    data = json.loads(line)

    assert (
        data["level"],
        data["logger"],
        "glpat-abcdefghijklmnopqrstuvwxyz" in data["message"],
        "<masked-token>" in data["message"],
        "gcp_abcdefghijklmnopqrstuvwxyz" in data["exception"],
        "<masked-gcp-service-account>" in data["exception"],
        data["repo"],
        data["lane"],
        "secret" in data,
        "signature" in data,
    ) == (
        "INFO",
        "test_logger",
        False,
        True,
        False,
        True,
        "example-org/repo1",
        "model",
        False,
        False,
    )


def test_service_tracing_middleware_adds_headers_and_skips_probes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test HTTP tracing middleware attaches trace headers to endpoints but skips trace spans for probe paths."""
    sent_payloads: list[tuple[str, dict[str, Any]]] = []
    tracer = get_tracer()
    tracer.enabled = True
    monkeypatch.setattr(
        tracer,
        "export_encoded",
        lambda sig, body, ct: (
            sent_payloads.append((str(OtlpSignal(sig)), decode_export(OtlpSignal(sig), body, ct))),
            True,
        )[1],
    )

    settings = _make_settings(repos=["example-org/repo1"])
    webhook_secret = "secret-1"
    app = create_service_app(settings=settings, webhook_secret=webhook_secret)

    with TestClient(app) as client:
        res_health = client.get("/healthz")
        res_ready = client.get("/readyz")
        res_metrics = client.get("/metrics")

        payload = json.dumps(
            {"repository": {"full_name": "example-org/repo1"}, "action": "opened"}
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: "deliv-trace-1",
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload, "secret-1"),
        }
        res_webhook = client.post("/webhooks/github", content=payload, headers=headers)

    assert (
        res_health.status_code,
        "X-Process-Time" in res_health.headers,
        "X-Trace-ID" in res_health.headers,
        res_ready.status_code,
        "X-Process-Time" in res_ready.headers,
        "X-Trace-ID" in res_ready.headers,
        res_metrics.status_code,
        "X-Process-Time" in res_metrics.headers,
        "X-Trace-ID" in res_metrics.headers,
        res_webhook.status_code,
        "X-Process-Time" in res_webhook.headers,
        "X-Trace-ID" in res_webhook.headers,
        "traceparent" in res_webhook.headers,
    ) == (
        200,
        True,
        False,
        200,
        True,
        False,
        200,
        True,
        False,
        202,
        True,
        True,
        True,
    )


def test_service_creates_single_server_span_and_no_probe_spans(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The Service creates exactly one server span per request and none for probe paths (#5003)."""
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    import devops_cli.server.service as service_module

    assert not hasattr(service_module, "_service_trace_middleware"), (
        "_service_trace_middleware must be removed in favor of maintained FastAPI telemetry"
    )

    sent_payloads: list[tuple[str, dict[str, Any]]] = []
    tracer = get_tracer()
    tracer.enabled = True
    monkeypatch.setattr(
        tracer,
        "export_encoded",
        lambda sig, body, ct: (
            sent_payloads.append((str(OtlpSignal(sig)), decode_export(OtlpSignal(sig), body, ct))),
            True,
        )[1],
    )

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: provider)

    settings = _make_settings(repos=["example-org/repo1"])
    webhook_secret = "secret-1"
    app = create_service_app(
        settings=settings, webhook_secret=webhook_secret, tracer_provider=provider
    )

    with TestClient(app) as client:
        client.get("/healthz")
        client.get("/readyz")
        client.get("/metrics")

        probe_server_spans = [s for s in exporter.get_finished_spans() if s.kind.name == "SERVER"]
        assert len(probe_server_spans) == 0, (
            f"Expected 0 probe server spans, got {probe_server_spans}"
        )
        server_payload_spans = [
            span
            for _, p in sent_payloads
            for rs in p.get("resourceSpans", [])
            for ss in rs.get("scopeSpans", [])
            for span in ss.get("spans", [])
            if span.get("kind") in ("SPAN_KIND_SERVER", "server")
        ]
        assert len(server_payload_spans) == 0, "Server span sent for probe paths"

        payload = json.dumps(
            {"repository": {"full_name": "example-org/repo1"}, "action": "opened"}
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: "deliv-trace-1",
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload, "secret-1"),
        }
        res_webhook = client.post("/webhooks/github", content=payload, headers=headers)
        assert res_webhook.status_code == 202

        webhook_server_spans = [s for s in exporter.get_finished_spans() if s.kind.name == "SERVER"]
        assert len(webhook_server_spans) == 1, (
            f"Expected exactly 1 server span for webhook, got {len(webhook_server_spans)}: {webhook_server_spans}"
        )
        assert webhook_server_spans[0].name == "POST /webhooks/github"
        assert webhook_server_spans[0].attributes is not None
        assert webhook_server_spans[0].attributes.get("http.route") == "/webhooks/github"
        server_payload_spans_after = [
            span
            for _, p in sent_payloads
            for rs in p.get("resourceSpans", [])
            for ss in rs.get("scopeSpans", [])
            for span in ss.get("spans", [])
            if span.get("kind") in ("SPAN_KIND_SERVER", "server")
        ]
        assert len(server_payload_spans_after) == 0, (
            f"Expected no duplicate server span via tracer._send_payload, got {server_payload_spans_after}"
        )


# ── A GraphQL budget refusal holds every repository's rounds (#1400) ──────────
# The Service takes the reader of the time a failed round names. No roadmap job reads a board
# any more, so no product reader names one (ADR 0042); these cases give the Service the reader
# of a GraphQL budget refusal's reset, and test the pause itself.

REPO_A, REPO_B = "example-org/repo1", "example-org/repo2"
RESET = datetime(2026, 10, 8, 13, tzinfo=UTC)
RESUME = RESET + timedelta(seconds=CONST_GH_RATE_LIMIT_CLOCK_SKEW_BOUND_SECONDS)
"""The reset plus the bound on how late GitHub still reports the window that ended (#1364): when
rounds start again."""
WAIT_LINE = (
    "No repository starts a Service round before 2026-10-08T13:00:05+00:00, the time the failed "
    "round for {repo} named; the triggers that arrive until then run as one round per lane of "
    "each repository."
)


class _Clock:
    """The Service's clock, set by the test, advancing time_machine when active."""

    def __init__(self, now: datetime, traveller: Any = None) -> None:
        self._now = now
        self._traveller = traveller

    @property
    def now(self) -> datetime:
        return self._now

    @now.setter
    def now(self, value: datetime) -> None:
        self._now = value
        if self._traveller is not None:
            self._traveller.move_to(value, tick=False)

    def __call__(self) -> datetime:
        return self._now


def _low_budget(reset: datetime = RESET) -> GraphQLBudget:
    return GraphQLBudget(cost=1, limit=5000, remaining=40, used=4960, reset_at=reset)


def _refuse_read(reset: datetime = RESET) -> None:
    """What a refused GraphQL read raises: the refusal names the budget's reset."""
    require_budget(_low_budget(reset), 12, "board #1 items")


def _budget_pause_until(exc: Exception) -> datetime | None:
    """The time before which no round starts after `exc`: the reset a budget refusal names,
    plus the bound on how late GitHub still reports the window that ended; None for any other
    error."""
    reset = (
        exc.details.get(CONST_GRAPHQL_REFUSAL_RESET_KEY)
        if isinstance(exc, GitHubRateLimitError)
        else None
    )
    if reset is None:
        return None
    return datetime.fromisoformat(reset) + timedelta(
        seconds=CONST_GH_RATE_LIMIT_CLOCK_SKEW_BOUND_SECONDS
    )


class _Rounds:
    """The jobs each repository's worker ran, the first `refusing` rounds raising `refusal`."""

    def __init__(self, refusal: Callable[[], None], refusing: dict[str, int]) -> None:
        self.refusal = refusal
        self.refusing = dict(refusing)
        self.batches: dict[str, list[TriggerBatch]] = {REPO_A: [], REPO_B: []}
        self.done: queue.Queue[str] = queue.Queue()

    def __call__(self, batch: TriggerBatch) -> None:
        self.batches[batch.repo].append(batch)
        try:
            if self.refusing.get(batch.repo, 0) >= len(self.batches[batch.repo]):
                self.refusal()
        finally:
            self.done.put(batch.repo)

    def wait(self, count: int, manager: ServiceManager) -> list[str]:
        """The repositories of the next `count` rounds to finish, once every worker is idle, so
        a failed round's pause is in place."""
        finished = sorted(self.done.get(timeout=THREAD_HANDOFF_BOUND_SECONDS) for _ in range(count))
        assert all(
            worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS) for worker in manager.workers.values()
        )
        return finished

    def held(self, manager: ServiceManager) -> bool:
        """Whether no round started for the triggers just enqueued: a worker whose batch may run
        is waited for until it has run, so an idle worker and no finished round mean the pause
        held every batch."""
        assert all(
            worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS) for worker in manager.workers.values()
        )
        return self.done.empty()

    def triggers(self) -> dict[str, list[int]]:
        return {repo: [sum(b.counts.values()) for b in done] for repo, done in self.batches.items()}


def _service(
    jobs: Mapping[str, Callable[[TriggerBatch], None]],
    clock: _Clock,
    reader: PauseReader = _budget_pause_until,
    *,
    drain_seconds: float = THREAD_HANDOFF_BOUND_SECONDS,
    cut_seconds: float = THREAD_HANDOFF_BOUND_SECONDS,
) -> ServiceManager:
    """The Service over both repositories, one worker per lane each, the workers started, with no
    poll loop."""
    server = FakeServer(server_type="valkey")
    client = valkey_client_on(server)
    state = SharedState(client, "42", clock=lambda: clock().timestamp())
    assert state.write_sentinel()
    windows = RequestWindows(client, "42", RequestLimits(500, 60, 400))
    manager = ServiceManager(
        config=_make_settings(repos=[REPO_A, REPO_B]).service,
        webhook_secret="",
        jobs=jobs,
        clock=clock,
        sleep_func=asyncio.sleep,
        pause_until=reader,
        drain_seconds=drain_seconds,
        cut_seconds=cut_seconds,
        shared_state=state,
        windows=windows,
    )
    for worker in manager.workers.values():
        worker.start()
    return manager


def _trigger(manager: ServiceManager, *repos: str) -> None:
    for repo in repos:
        manager.enqueue_trigger(repo, "webhook", "issues", "labeled")


def _wait_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == "devops_cli.server.service" and r.getMessage().startswith("No repository")
    ]


def _drain_in_thread(manager: ServiceManager) -> tuple[threading.Thread, list[bool]]:
    """Start the stop of `manager` in a thread of its own, as SIGTERM starts it in the pod; the
    list gets its result."""
    drained: list[bool] = []
    thread = threading.Thread(
        target=lambda: drained.append(asyncio.run(manager.drain_and_stop())), daemon=True
    )
    thread.start()
    return thread, drained


# ── A round of one lane never waits for a round of another lane (#1532, #5553) ──

STATUS_LANE, TRIAGE_LANE, MODEL_LANE = ("metrics", "retitle", "refine")
"""Three default lanes: one of a row that calls no model, the `retitle` lane (which runs the
intake row after #4567 removed the Service intake lane), and one of a row that calls the model."""


class _Lanes:
    """One repository's lane jobs: the model lane's first round blocks, as on a slow model,
    until the test lets it go; every round is recorded by lane."""

    def __init__(self, lane_names: Sequence[str] = (STATUS_LANE, MODEL_LANE)) -> None:
        self.model_started = threading.Event()
        self.model_answers = threading.Event()
        self.model_released: bool | None = None
        self.batches: dict[str, list[TriggerBatch]] = {lane: [] for lane in lane_names}
        self.most_at_once = dict.fromkeys(self.batches, 0)
        self._running = dict.fromkeys(self.batches, 0)
        self._lock = threading.Lock()

    def jobs(self) -> dict[str, Callable[[TriggerBatch], None]]:
        return {lane: partial(self._round, lane) for lane in self.batches}

    def _round(self, lane: str, batch: TriggerBatch) -> None:
        with self._lock:
            self.batches[lane].append(batch)
            self._running[lane] += 1
            self.most_at_once[lane] = max(self.most_at_once[lane], self._running[lane])
        try:
            if lane == MODEL_LANE and len(self.batches[lane]) == 1:
                self.model_started.set()
                self.model_released = self.model_answers.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)
        finally:
            with self._lock:
                self._running[lane] -= 1


def _lanes_app(lanes: _Lanes) -> FastAPI:
    """The Service over one repository with the two lanes' jobs."""
    return create_service_app(
        jobs=lanes.jobs(), settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1"
    )


def _post(client: TestClient, event: str, action: str, delivery: str) -> int:
    """Deliver a signed webhook for repository A; the response's status."""
    payload = json.dumps(
        {"repository": {"full_name": REPO_A}, "action": action, "sender": {"login": "alice"}}
    ).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        CONST_GH_WEBHOOK_EVENT_HEADER: event,
        CONST_GH_WEBHOOK_DELIVERY_HEADER: delivery,
        CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload, "secret-1"),
    }
    return client.post("/webhooks/github", content=payload, headers=headers).status_code


def test_service_app_quiets_httpx_loggers() -> None:
    """`create_service_app` and `service_log_config` keep `httpx`, `httpx2`, and `httpcore` at
    `WARNING` so every GitHub and Gateway request is not logged at `INFO` (#792)."""
    from devops_cli.server.json_logs import service_log_config

    for name in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(name).setLevel(logging.INFO)
    create_service_app(settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1")
    log_cfg = service_log_config("INFO")["loggers"]
    assert (
        logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING,
        logging.getLogger("httpx2").getEffectiveLevel() >= logging.WARNING,
        logging.getLogger("httpcore").getEffectiveLevel() >= logging.WARNING,
        log_cfg["httpx"]["level"],
        log_cfg["httpx2"]["level"],
        log_cfg["httpcore"]["level"],
    ) == (True, True, True, logging.WARNING, logging.WARNING, logging.WARNING)


# ── One router verifies each provider its own way and delivers to its consumers (#1386) ──────

ROUTER_LOGGER = "devops_cli.server.routes.webhooks"


def _event_payload(
    action: str | None = "opened", *, sender: str = "alice", **extra: Any
) -> dict[str, Any]:
    """What GitHub sends for repository A, with the fields the Service reads and the rest it
    ignores."""
    return {
        "repository": {"full_name": REPO_A, "default_branch": "main"},
        "action": action,
        "sender": {"login": sender},
        **extra,
    }


def _github_post(
    client: TestClient,
    event: str,
    payload: dict[str, Any],
    delivery: str,
    *,
    route: str = "github",
    secret: str = "secret-1",
    headers: Mapping[str, str | bytes] | None = None,
) -> Any:
    """Deliver `payload` as `event`, signed with `secret`; the response."""
    body = json.dumps(payload).encode("utf-8")
    sent = {
        "Content-Type": "application/json",
        CONST_GH_WEBHOOK_EVENT_HEADER: event,
        CONST_GH_WEBHOOK_DELIVERY_HEADER: delivery,
        CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(body, secret),
        **(headers or {}),
    }
    return client.post(f"/webhooks/{route}", content=body, headers=sent)


def _lanes_settled(app: FastAPI) -> bool:
    """Whether every worker has run what was enqueued for it."""
    workers = app.state.service_manager.workers.values()
    return all(worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS) for worker in workers)


def _webhook_keys(lanes: _Lanes) -> dict[str, list[tuple[str, str, str]]]:
    """The webhook trigger keys each lane's rounds ran, the start-up poll left out."""
    return {
        lane: [key for batch in batches for key in batch.counts if key[0] == "webhook"]
        for lane, batches in lanes.batches.items()
    }


def _subjects(lanes: _Lanes) -> dict[str, set[int]]:
    """The subjects of the triggers of each lane's rounds (#5553)."""
    return {
        lane: {subject for batch in batches for subject in batch.subjects}
        for lane, batches in lanes.batches.items()
    }


def _unblocked_lanes(
    lane_names: Sequence[str] = (STATUS_LANE, TRIAGE_LANE, MODEL_LANE),
) -> _Lanes:
    """Lane jobs that record their rounds, the model lane's start-up round answering at once."""
    lanes = _Lanes(lane_names)
    lanes.model_answers.set()
    return lanes


def _delivery_series(client: TestClient) -> dict[tuple[str, str, str], float]:
    """The deliveries counter as /metrics exports it: {(provider, event, outcome): count}."""
    return {
        (sample.labels["provider"], sample.labels["event"], sample.labels["outcome"]): sample.value
        for family in text_string_to_metric_families(client.get("/metrics").text)
        for sample in family.samples
        if sample.name == CONST_SERVICE_METRIC_WEBHOOK_DELIVERIES and sample.value > 0
    }


@pytest.mark.parametrize(
    ("event", "payload"),
    [
        ("create", _event_payload(None, ref="v1", ref_type="tag")),
        ("delete", _event_payload(None, ref="v1", ref_type="tag")),
        ("workflow_run", _event_payload("completed")),
        ("milestone", _event_payload("closed")),
    ],
)
def test_an_event_no_consumer_subscribes_to_gets_no_subscriber_and_starts_no_round(
    event: str, payload: dict[str, Any]
) -> None:
    """Branch and tag creations/deletions, milestones and every other event the roadmap's jobs
    read nothing from are acknowledged and run nothing. A repeat of such a delivery is
    acknowledged again, since the delivery cache holds only deliveries a consumer took."""
    lanes = _unblocked_lanes()
    app = _lanes_app(lanes)
    with TestClient(app) as client:
        responses = [_github_post(client, event, payload, "unsubscribed-1") for _ in range(2)]
        settled = _lanes_settled(app)
    assert ([(r.status_code, r.json()) for r in responses], settled, _webhook_keys(lanes)) == (
        [(200, {"status": "no_subscriber"})] * 2,
        True,
        {STATUS_LANE: [], TRIAGE_LANE: [], MODEL_LANE: []},
    )


@pytest.mark.parametrize("action", ["opened", "edited", "reopened"])
def test_a_subscribed_issues_delivery_creates_its_intake_unit_and_queues_no_full_round(
    action: str, cluster: Any
) -> None:
    """A delivery of `issues` opened, edited or reopened with an issue number submits a
    `roadmap-intake` Workflow directly and queues no full round on any lane (#4567)."""
    lanes = _unblocked_lanes()
    app = _lanes_app(lanes)
    with TestClient(app) as client:
        payload = _event_payload(action, issue={"number": 42})
        response = _github_post(client, "issues", payload, f"scoped-{action}")
        settled = _lanes_settled(app)

    created = [
        call[1]["body"]
        for call in cluster.custom_objects.calls
        if call[0] == "create_namespaced_custom_object" and call[1]["plural"] == "workflows"
    ]
    assert (
        response.status_code,
        response.json(),
        settled,
        _webhook_keys(lanes),
        len(created),
    ) == (
        202,
        {"status": "accepted"},
        True,
        {
            STATUS_LANE: [],
            TRIAGE_LANE: [],
            MODEL_LANE: [],
        },
        1,
    )
    assert created[0]["spec"]["workflowTemplateRef"] == {"name": "roadmap-intake"}
    params = {p["name"]: p["value"] for p in created[0]["spec"]["arguments"]["parameters"]}
    assert (params["repo_path"], params["item"]) == (REPO_A.casefold(), "42")


ALTERNATIVES_LANE = "alternatives"


def _internal_keys(lanes: _Lanes) -> dict[str, list[tuple[str, str, str]]]:
    """The internal trigger keys each lane's rounds ran (#9817)."""
    return {
        lane: [key for batch in batches for key in batch.counts if key[0] == "internal"]
        for lane, batches in lanes.batches.items()
    }


def test_the_app_bots_own_event_reaches_neither_lane() -> None:
    """The roadmap's own writes come back as webhooks from the GitHub App's bot. The roadmap
    consumer refuses them, and answers with the reason."""
    lanes = _unblocked_lanes()
    app = _lanes_app(lanes)
    with TestClient(app) as client:
        response = _github_post(
            client, "issues", _event_payload("opened", sender="BOT-ACCOUNT[bot]"), "own-write-1"
        )
        settled = _lanes_settled(app)
    assert (response.status_code, response.json(), settled, _webhook_keys(lanes)) == (
        200,
        {"status": "ignored_own_write"},
        True,
        {STATUS_LANE: [], TRIAGE_LANE: [], MODEL_LANE: []},
    )


def test_a_consumer_receives_only_the_events_it_subscribes_to() -> None:
    """A consumer a test declares, with a recording delivery target, takes the events it names
    from its provider. The roadmap consumer is not among the consumers given, so an event it
    would take has no subscriber."""
    received: list[tuple[str, str, str]] = []
    recorder = _recording_consumer(frozenset({"issue_comment"}), received)
    app = create_service_app(
        settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1", consumers=[recorder]
    )
    with TestClient(app) as client:
        answers = [
            _github_post(client, event, _event_payload(action), f"recorder-{n}").json()
            for n, (event, action) in enumerate(
                [("issue_comment", "created"), ("issues", "opened"), ("push", "")]
            )
        ]
    assert (answers, received) == (
        [{"status": "accepted"}, {"status": "no_subscriber"}, {"status": "no_subscriber"}],
        [(REPO_A, "issue_comment", "created")],
    )


def test_each_event_that_the_service_takes_is_an_event_that_the_hook_must_send() -> None:
    """The consumer events are a subset of the hook events (#5035). Each event that a GitHub
    consumer of the Service takes, and each webhook event that a batch key of a due-table row
    names, is an event that `devops repos onboard` and setup step 8 require of the repository
    hook. A consumer of an event that the hook does not send would never get a delivery."""
    manager = ServiceManager(
        config=_make_settings(repos=[REPO_A]).service,
        webhook_secret="",
        jobs={"lane": lambda _batch: None},
        clock=lambda: datetime(2026, 11, 16, tzinfo=UTC),
        sleep_func=asyncio.sleep,
    )
    consumed = frozenset[str]().union(
        *(
            consumer.events
            for consumer in service_consumers(manager)
            if consumer.provider == WebhookProviderName.GITHUB
        )
    )
    keyed = {
        event
        for row in DEFAULT_DUE_TABLE
        for source, event, _action in row.batch_keys
        if source == CONST_SERVICE_SOURCE_WEBHOOK
    }

    assert (consumed - CONST_ROADMAP_WEBHOOK_EVENTS, keyed - consumed, bool(consumed)) == (
        frozenset(),
        set(),
        True,
    )


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"action": "opened", "sender": {}}, "sender.login"),
        ({"action": "opened", "repository": {}}, "repository.full_name"),
        (
            {"action": 7, "repository": {"full_name": REPO_A}, "sender": {}},
            "action: Input should be a valid string; sender.login",
        ),
    ],
)
def test_a_payload_missing_a_field_the_service_reads_gets_400_naming_the_field(
    payload: dict[str, Any], field: str
) -> None:
    """A body that is signed but does not validate gets 400 naming the failing fields' paths,
    within the bound on error details. An unsigned one gets 401 before validation, so the
    schema can't be probed without a secret."""
    app = create_service_app(settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1")
    with TestClient(app) as client:
        invalid = _github_post(client, "issues", payload, "invalid-1")
        unsigned = _github_post(client, "issues", payload, "invalid-2", secret="wrong")
    detail = invalid.json()["error"]
    assert (
        invalid.status_code,
        field in detail,
        len(detail) <= CONST_MAX_ERROR_DETAIL_LENGTH,
        unsigned.status_code,
        unsigned.json(),
    ) == (400, True, True, 401, {"error": "invalid signature"})


def test_whole_error_text_for_a_payload_without_a_repository_name() -> None:
    """The 400 names the field and why, and nothing from the body."""
    app = create_service_app(settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1")
    with TestClient(app) as client:
        response = _github_post(client, "issues", {"repository": {}, "zen": "x" * 500}, "bare-1")
    assert (response.status_code, response.json()) == (
        400,
        {"error": "invalid payload: repository.full_name: Field required"},
    )


def test_a_signature_header_with_non_ascii_text_is_refused_with_401() -> None:
    """A digest is hex, so a header that carries other text can't match, and the check says so
    rather than failing the request (the header's bytes, which HTTP does not limit to ASCII)."""
    app = create_service_app(settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1")
    with TestClient(app) as client:
        response = _github_post(
            client,
            "issues",
            _event_payload(),
            "non-ascii-1",
            headers={CONST_GH_WEBHOOK_SIGNATURE_HEADER: "sha256=é".encode()},
        )
    assert (response.status_code, response.json()) == (401, {"error": "invalid signature"})


def test_one_delivery_writes_one_record_with_its_six_keys_and_no_secret(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A delivery's record carries the provider, event, action, delivery, repository and outcome.
    It never carries the body, the signature or an Authorization header's value."""
    app = create_service_app(settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1")
    payload = _event_payload("opened", issue={"body": "body-marker-5678"})
    signature = _sign(json.dumps(payload).encode("utf-8"), "secret-1")
    with caplog.at_level(logging.INFO, logger=ROUTER_LOGGER), TestClient(app) as client:
        _github_post(
            client,
            "issues",
            payload,
            "record-1",
            headers={"Authorization": "Bearer token-marker-1234"},
        )
    records = [record for record in caplog.records if record.name == ROUTER_LOGGER]
    line = JsonLogFormatter().format(records[0])
    written = {key: value for key, value in json.loads(line).items() if key != "time"}
    assert (len(records), written) == (
        1,
        {
            "level": "INFO",
            "logger": ROUTER_LOGGER,
            "message": "Webhook delivery handled.",
            "provider": "github",
            "event": "issues",
            "action": "opened",
            "delivery": "record-1",
            "repo": REPO_A,
            "outcome": "accepted",
        },
    )
    leaked = [text for text in (signature, "token-marker-1234", "body-marker-5678") if text in line]
    assert leaked == []


def test_header_values_in_the_record_and_the_counter_are_bounded(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The event and delivery headers are text any sender can choose. The record keeps their
    first 256 characters, and the counter files an event no consumer subscribes to under
    "other", so a flood of event names grows no series."""
    app = create_service_app(settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1")
    with caplog.at_level(logging.INFO, logger=ROUTER_LOGGER), TestClient(app) as client:
        response = _github_post(client, "e" * 1000, _event_payload(), "d" * 1000)
        series = _delivery_series(client)
    record = next(record for record in caplog.records if record.name == ROUTER_LOGGER)
    assert (response.json(), record.event, record.delivery, series) == (
        {"status": "no_subscriber"},
        "e" * 256,
        "d" * 256,
        {("github", "other", "no_subscriber"): 1.0},
    )


def test_every_path_counts_its_delivery_by_provider_event_and_outcome() -> None:
    """Accepted, repeated, pong, own-write, no-subscriber, refused and draining deliveries
    all count under the provider, the event (an undeclared one as "other") and the outcome. The
    App bot's own write counts as `self`, apart from the other ignored deliveries, so an echo
    loop with another bot shows in the counter (#2475)."""
    app = create_service_app(settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1")
    with TestClient(app) as client:
        statuses = [
            _github_post(client, "issues", _event_payload(), "count-1").status_code,
            _github_post(client, "issues", _event_payload(), "count-1").status_code,
            _github_post(
                client, "issues", _event_payload(sender="bot-account[bot]"), "count-2"
            ).status_code,
            _github_post(client, "ping", _event_payload(None), "count-3").status_code,
            _github_post(client, "issue_comment", _event_payload(), "count-4").status_code,
            _github_post(client, "made-up-1", _event_payload(), "count-5").status_code,
            _github_post(client, "made-up-2", _event_payload(), "count-6").status_code,
            _github_post(client, "issues", _event_payload(), "count-7", secret="wrong").status_code,
            _github_post(
                client,
                "issues",
                _event_payload(),
                "count-8",
                headers={"Content-Type": "text/plain"},
            ).status_code,
            client.post(
                "/webhooks/github",
                content=b"{}",
                headers={
                    "Content-Type": "application/json",
                    CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
                },
            ).status_code,
            _github_post(
                client, "issues", {"action": "opened", "repository": {}}, "count-9"
            ).status_code,
        ]
    statuses.append(_github_post(client, "issues", _event_payload(), "count-10").status_code)
    assert (statuses, _delivery_series(client)) == (
        [202, 200, 200, 200, 202, 200, 200, 401, 415, 400, 400, 503],
        {
            ("github", "issues", "accepted"): 1.0,
            ("github", "issue_comment", "accepted"): 1.0,
            ("github", "issues", "ignored"): 1.0,
            ("github", "issues", "self"): 1.0,
            ("github", "ping", "ignored"): 1.0,
            ("github", "other", "no_subscriber"): 2.0,
            ("github", "issues", "rejected"): 5.0,
        },
    )


@pytest.mark.parametrize("digits", [5000, 4301, 4300, 20])
def test_a_content_length_over_the_cap_gets_413_whatever_its_number_of_digits(
    digits: int, caplog: pytest.LogCaptureFixture
) -> None:
    """A declared length above the cap is refused before the body is read, however many digits it
    has: it writes its one record and counts once. Python converts no more than 4300 digits to an
    integer, so the digits are counted first."""
    app = create_service_app(settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1")
    with caplog.at_level(logging.INFO, logger=ROUTER_LOGGER), TestClient(app) as client:
        response = _github_post(
            client, "issues", _event_payload(), "length-1", headers={"Content-Length": "9" * digits}
        )
        series = _delivery_series(client)
    outcomes = [record.outcome for record in caplog.records if record.name == ROUTER_LOGGER]
    assert (response.status_code, response.json(), outcomes, series) == (
        413,
        {"error": "payload too large"},
        ["rejected"],
        {("github", "issues", "rejected"): 1.0},
    )


def test_a_content_length_padded_with_zeros_is_judged_by_its_value() -> None:
    """Leading zeros are part of a valid Content-Length, so a small number written with thousands
    of them is no larger than the cap."""
    app = create_service_app(settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1")
    with TestClient(app) as client:
        response = _github_post(
            client,
            "issues",
            _event_payload(),
            "length-2",
            headers={"Content-Length": "0" * 5000 + "2"},
        )
    assert (response.status_code, response.json()) == (202, {"status": "accepted"})


def _body_that_records_its_read(reads: list[str]) -> Iterator[bytes]:
    """The body of an `issues` delivery, which writes to `reads` when the server reads it."""
    reads.append("read")
    yield json.dumps(_event_payload()).encode("utf-8")


@pytest.mark.parametrize(
    ("headers", "status", "error", "reads"),
    [
        ({}, 401, "missing signature", []),
        ({CONST_GH_WEBHOOK_SIGNATURE_HEADER: ""}, 401, "missing signature", []),
        (
            {
                CONST_GH_WEBHOOK_SIGNATURE_HEADER: "sha256=0",
                "Content-Length": str(CONST_SERVICE_MAX_BODY_BYTES + 1),
            },
            413,
            "payload too large",
            [],
        ),
        ({CONST_GH_WEBHOOK_SIGNATURE_HEADER: "sha256=0"}, 401, "invalid signature", ["read"]),
    ],
    ids=["unsigned", "empty-signature", "declared-above-the-cap", "signed-within-the-cap"],
)
def test_the_route_reads_the_body_only_of_a_signed_delivery_within_the_cap(
    headers: dict[str, str], status: int, error: str, reads: list[str]
) -> None:
    """A delivery without a signature, or one that declares a length above the cap, is refused
    before the route reads its body, and counts once as rejected (#2476). The route reads the body
    of a signed delivery within the cap, to check its signature. The TestClient reads a body only
    when the app asks for it, so the body records whether the route read it."""
    recorded: list[str] = []
    app = create_service_app(settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1")
    with TestClient(app) as client:
        response = client.post(
            "/webhooks/github",
            content=_body_that_records_its_read(recorded),
            headers={
                "Content-Type": "application/json",
                CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
                CONST_GH_WEBHOOK_DELIVERY_HEADER: "unread-1",
                **headers,
            },
        )
        series = _delivery_series(client)
    assert (response.status_code, response.json(), recorded, series) == (
        status,
        {"error": error},
        reads,
        {("github", "issues", "rejected"): 1.0},
    )


def test_the_detail_of_an_invalid_payload_is_cut_to_the_bound_on_error_details() -> None:
    """A payload model's failed fields can add up to more than the bound on error details, as a
    model with long field names does, and the text that names them is cut to it."""
    wide_model = create_model("WidePayload", **{"f" * 300: (str, ...)})
    with pytest.raises(ValidationError) as failure:
        wide_model.model_validate_json("{}")
    prefix = "invalid payload: "
    assert invalid_payload_detail(failure.value) == prefix + "f" * (
        CONST_MAX_ERROR_DETAIL_LENGTH - len(prefix)
    )


def _recording_consumer(
    events: frozenset[str], received: list[tuple[str, str, str]]
) -> WebhookConsumer:
    """A consumer of GitHub's `events` that takes every payload and records what it receives."""
    return WebhookConsumer(
        name="recorder",
        provider=WebhookProviderName.GITHUB,
        events=events,
        deliver=lambda repo, event, action: received.append((repo, event, action)),
    )


def _refusing_consumer(name: str, refusal: str, delivered: list[str]) -> WebhookConsumer:
    """A consumer of `issues` that refuses every payload with the status `refusal`."""
    return WebhookConsumer(
        name=name,
        provider=WebhookProviderName.GITHUB,
        events=frozenset({"issues"}),
        deliver=lambda repo, event, action: delivered.append(name),
        refusal=lambda payload: refusal,
    )


@pytest.mark.parametrize("order", [("first", "second"), ("second", "first")])
def test_when_every_subscribed_consumer_refuses_the_first_refusals_status_answers(
    order: tuple[str, str],
) -> None:
    """A payload that every consumer subscribed to its event refuses is delivered to none, and
    the answer carries the status of the consumer declared first."""
    delivered: list[str] = []
    consumers = [_refusing_consumer(name, f"refused_by_{name}", delivered) for name in order]
    app = create_service_app(
        settings=_make_settings(repos=[REPO_A]), webhook_secret="secret-1", consumers=consumers
    )
    with TestClient(app) as client:
        response = _github_post(client, "issues", _event_payload(), "refused-1")
        series = _delivery_series(client)
    assert (response.status_code, response.json(), delivered, series) == (
        200,
        {"status": f"refused_by_{order[0]}"},
        [],
        {("github", "issues", "ignored"): 1.0},
    )


def test_a_consumer_whose_refusal_is_empty_text_still_refuses_the_payload() -> None:
    """Only None takes a payload: a refusal that is the empty text is a refusal, which the
    answer carries, and the delivery is neither taken nor lost to a failed request."""
    delivered: list[str] = []
    app = create_service_app(
        settings=_make_settings(repos=[REPO_A]),
        webhook_secret="secret-1",
        consumers=[_refusing_consumer("empty", "", delivered)],
    )
    with TestClient(app) as client:
        response = _github_post(client, "issues", _event_payload(), "refused-2")
        series = _delivery_series(client)
    assert (response.status_code, response.json(), delivered, series) == (
        200,
        {"status": ""},
        [],
        {("github", "issues", "ignored"): 1.0},
    )


def test_validate_service_mode_accepts_valid_configuration() -> None:
    """Validate that valid service settings return the configured webhook secret."""
    from devops_cli.server.service import validate_service_mode

    settings = _make_settings(repos=[REPO_A])
    secret = validate_service_mode(
        settings,
        raw_webhook_secret="sec-123",
        has_private_key=True,
    )
    assert secret == "sec-123"


def test_validate_service_mode_rejects_reload_flag() -> None:
    """Validate that reload mode raises an error in service mode."""
    from devops_cli.server.service import validate_service_mode

    settings = _make_settings(repos=[REPO_A])
    with pytest.raises(ValueError, match="does not support auto-reload"):
        validate_service_mode(settings, reload=True)


def test_validate_service_mode_rejects_multiple_workers() -> None:
    """Validate that multiple workers raise an error in service mode."""
    from devops_cli.server.service import validate_service_mode

    settings = _make_settings(repos=[REPO_A])
    with pytest.raises(ValueError, match="does not support multiple worker processes"):
        validate_service_mode(settings, workers=2)


# ── An idle repository polls less often (#3672) ─────────────────────────────


def _idle_manager(idle: IdleRepos, now: list[datetime], poll_interval: int = 300) -> ServiceManager:
    return ServiceManager(
        config=_make_settings(repos=["example-org/repo1"], poll_interval=poll_interval).service,
        webhook_secret="",
        jobs={"lane": lambda _batch: None},
        clock=lambda: now[0],
        sleep_func=asyncio.sleep,
        idle=idle,
    )


def _pending(manager: ServiceManager) -> int:
    return sum(worker.pending_triggers for worker in manager.workers.values())


_CLOSED_METRIC = "devops_cli_service_roadmap_items_closed_total"


def _closed_series(client: TestClient) -> dict[tuple[str, str], float]:
    """The closed-items counter as /metrics exports it: {(repo, reason): count}."""
    return {
        (sample.labels["repo"], sample.labels["reason"]): sample.value
        for family in text_string_to_metric_families(client.get("/metrics").text)
        for sample in family.samples
        if sample.name == _CLOSED_METRIC
    }


def _closed_payload(
    *,
    action: str = "closed",
    labels: tuple[str, ...] = ("priority/p1-high",),
    state_reason: str | None = "completed",
    sender: str = "human-user",
) -> bytes:
    return json.dumps(
        {
            "repository": {"full_name": "example-org/repo1"},
            "action": action,
            "sender": {"login": sender},
            "issue": {
                "number": 12,
                "labels": [{"name": name} for name in labels],
                "state_reason": state_reason,
            },
        }
    ).encode("utf-8")


def _post_issues(client: TestClient, payload: bytes, delivery: str) -> int:
    headers = {
        "Content-Type": "application/json",
        CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
        CONST_GH_WEBHOOK_DELIVERY_HEADER: delivery,
        CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload, "secret-1"),
    }
    return client.post("/webhooks/github", content=payload, headers=headers).status_code


def _closed_app() -> Any:
    settings = _make_settings(repos=["example-org/repo1"])
    return create_service_app(
        jobs={LANE: lambda batch: None},
        settings=settings,
        webhook_secret="secret-1",
    )


def test_a_closed_roadmap_item_counts_by_repo_and_reason() -> None:
    """#4580: an `issues` `closed` delivery of a `priority/*` issue adds 1 to its reason."""
    with TestClient(_closed_app()) as client:
        assert _post_issues(client, _closed_payload(state_reason="completed"), "closed-1") == 202

        assert _closed_series(client)[("example-org/repo1", "completed")] == 1


def test_a_closed_candidate_counts_nothing() -> None:
    """#4580: a closed issue that holds no `priority/*` label counts nothing."""
    with TestClient(_closed_app()) as client:
        assert _post_issues(client, _closed_payload(labels=("type/bug",)), "candidate-1") == 202

        assert _closed_series(client)[("example-org/repo1", "completed")] == 0


def test_a_close_with_no_reason_counts_unknown() -> None:
    """#4580: a close that GitHub gives no reason counts `unknown`."""
    with TestClient(_closed_app()) as client:
        assert _post_issues(client, _closed_payload(state_reason=None), "unknown-1") == 202

        assert _closed_series(client)[("example-org/repo1", "unknown")] == 1


def test_a_repeated_delivery_counts_once() -> None:
    """#4580: the same delivery id counts once."""
    with TestClient(_closed_app()) as client:
        payload = _closed_payload()
        assert _post_issues(client, payload, "repeat-1") == 202
        assert _post_issues(client, payload, "repeat-1") == 200

        assert _closed_series(client)[("example-org/repo1", "completed")] == 1


def test_a_close_by_the_app_bot_counts() -> None:
    """#4580: a close that the jobs make as the App bot counts."""
    with TestClient(_closed_app()) as client:
        payload = _closed_payload(sender="bot-account[bot]", state_reason="not_planned")
        assert _post_issues(client, payload, "bot-close-1") == 200

        assert _closed_series(client)[("example-org/repo1", "not_planned")] == 1


def test_the_counter_starts_at_zero_for_each_repo_and_reason() -> None:
    """#4580: the router primes the counter at 0 for each managed repository and reason."""
    from devops_cli.config.constants import CONST_SERVICE_ROADMAP_CLOSE_REASONS

    with TestClient(_closed_app()) as client:
        series = _closed_series(client)

    assert set(series) == {
        ("example-org/repo1", reason) for reason in CONST_SERVICE_ROADMAP_CLOSE_REASONS
    }
    assert set(series.values()) == {0.0}


def test_a_router_delivery_record_names_the_casefolded_repository_key() -> None:
    """The record that the router writes for a signed delivery of `Example-Org/Repo1` names the
    casefolded key of the repository, not the GitHub spelling (#4576). The delivery goes through
    the public route, and the handler carries the Service's formatter and repository filter."""
    logger = logging.getLogger("devops_cli.server.routes.webhooks")
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonLogFormatter())
    handler.addFilter(RepoContextFilter())
    previous_level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    app = create_service_app(
        jobs={LANE: lambda _batch: None},
        settings=_make_settings(repos=["Example-Org/Repo1"]),
        webhook_secret="secret-1",
    )
    body = json.dumps(
        {"zen": "Keep it logically awesome.", "repository": {"full_name": "Example-Org/Repo1"}}
    ).encode("utf-8")
    try:
        with TestClient(app) as client:
            client.post(
                "/webhooks/github",
                content=body,
                headers={
                    "Content-Type": "application/json",
                    CONST_GH_WEBHOOK_EVENT_HEADER: "ping",
                    CONST_GH_WEBHOOK_DELIVERY_HEADER: "router-record-1",
                    CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(body, "secret-1"),
                },
            )
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)

    records = [json.loads(line) for line in stream.getvalue().splitlines() if line]
    assert [
        record["repo"] for record in records if record.get("delivery") == "router-record-1"
    ] == ["example-org/repo1"]
