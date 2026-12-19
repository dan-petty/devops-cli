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
from pathlib import Path
from typing import Any

import pytest
import time_machine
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
    CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS,
    CONST_ROADMAP_URGENT_CHECKED_KEY,
    CONST_ROADMAP_URGENT_PLACED_KEY,
    CONST_ROADMAP_WEBHOOK_EVENTS,
    CONST_SERVICE_LANE_DEFAULT,
    CONST_SERVICE_MAX_BODY_BYTES,
    CONST_SERVICE_METRIC_JOB_SECONDS,
    CONST_SERVICE_METRIC_JOB_START_TIMESTAMP,
    CONST_SERVICE_METRIC_JOBS,
    CONST_SERVICE_METRIC_QUEUE_DEPTH,
    CONST_SERVICE_METRIC_ROUND_FAILURES,
    CONST_SERVICE_METRIC_TRIGGERS,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERIES,
    CONST_SERVICE_SOURCE_WEBHOOK,
    WebhookProviderName,
)
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig, Settings
from devops_cli.exceptions import (
    ConfigurationError,
    RoadmapRunError,
    ServiceStoppingError,
    SharedStateUnavailableError,
)
from devops_cli.exceptions.git import GitHubRateLimitError
from devops_cli.github.project_read import GraphQLBudget, require_budget
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.run import DEFAULT_DUE_TABLE, JobOutcome
from devops_cli.roadmap.service_stop import service_stopping
from devops_cli.roadmap.shared_state import RequestLimits, RequestWindows, SharedState
from devops_cli.roadmap.stores.listing_shared import TieredSnapshotStore
from devops_cli.roadmap.stores.listing_snapshot import (
    FileSnapshotStore,
    IncrementalListing,
    SnapshotStore,
)
from devops_cli.roadmap.stores.store import RoadmapStore, install_roadmap_store
from devops_cli.server.json_logs import JsonLogFormatter
from devops_cli.server.routes.webhooks import (
    HmacSha256,
    WebhookConsumer,
    create_webhook_router,
    invalid_payload_detail,
    roadmap_consumer,
    service_consumers,
)
from devops_cli.server.service import (
    IdleRepos,
    LaneWaker,
    PauseReader,
    RepoWorker,
    ServiceManager,
    TriggerBatch,
    create_service_app,
)
from devops_cli.telemetry.exporter import OtlpSignal
from devops_cli.telemetry.instruments import AI_REQUESTS_TOTAL, emit
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.telemetry.repo_context import RepoContextFilter
from devops_cli.telemetry.tracer import (
    OTelTelemetryClient,
    get_tracer,
    reset_tracer,
)
from tests.support.fakes.otlp import decode_export, metric_points, plain_attributes
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on
from tests.support.service_stop import stop_error
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until

LANE = CONST_SERVICE_LANE_DEFAULT
"""The one lane of the tests that run one job per repository."""

pytestmark = pytest.mark.usefixtures("keyring_store")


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


def test_webhook_delivery_and_batch_coalescing() -> None:
    """Test that incoming deliveries queue and coalesce into a TriggerBatch while job is active."""
    settings = _make_settings(repos=["example-org/repo1"], lanes={LANE: ["intake", "stage"]})
    webhook_secret = "secret-1"
    job_started = threading.Event()
    job_unblock = threading.Event()
    job_2_done = threading.Event()
    received_batches: list[TriggerBatch] = []
    unblocked: list[bool] = []

    def service_job(batch: TriggerBatch) -> None:
        if ("poll", "", "") in batch.counts and len(batch.counts) == 1:
            return
        received_batches.append(batch)
        if ("webhook", "issues", "opened") in batch.counts:
            job_started.set()
            unblocked.append(job_unblock.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS))
        elif ("webhook", "issues", "labeled") in batch.counts:
            job_2_done.set()

    app = create_service_app(
        jobs={LANE: service_job}, settings=settings, webhook_secret=webhook_secret
    )

    with TestClient(app) as client:
        # First delivery: triggers the job
        payload_1 = json.dumps(
            {
                "repository": {"full_name": "example-org/repo1"},
                "action": "opened",
                "sender": {"login": "human-user"},
            }
        ).encode("utf-8")
        headers_1 = {
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: "delivery-1",
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload_1, "secret-1"),
        }
        res_1 = client.post("/webhooks/github", content=payload_1, headers=headers_1)
        assert (res_1.status_code, res_1.json()["status"]) == (202, "accepted")

        # Wait until the job starts and is blocked
        assert job_started.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS) is True

        # Second delivery arriving while job 1 is running: must coalesce
        payload_2 = json.dumps(
            {
                "repository": {"full_name": "example-org/repo1"},
                "action": "labeled",
                "sender": {"login": "human-user"},
            }
        ).encode("utf-8")
        headers_2 = {
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: "delivery-2",
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload_2, "secret-1"),
        }
        res_2 = client.post("/webhooks/github", content=payload_2, headers=headers_2)
        assert (res_2.status_code, res_2.json()["status"]) == (202, "accepted")

        # Unblock first job and wait for worker to pick up coalesced batch
        job_unblock.set()
        assert job_2_done.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS) is True

    assert (len(received_batches), unblocked) == (2, [True])
    b1, b2 = received_batches[0], received_batches[1]
    assert (
        b1.repo,
        b1.counts[("webhook", "issues", "opened")],
        b2.repo,
        b2.counts[("webhook", "issues", "labeled")],
    ) == ("example-org/repo1", 1, "example-org/repo1", 1)


def test_webhook_authentication_rejections(caplog: pytest.LogCaptureFixture) -> None:
    """Test 401 signature rejections, 403 unmanaged repository refusal, and empty secret refusal."""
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
        # 4. Validly signed unmanaged repo payload -> 403
        payload_unmanaged = json.dumps(
            {
                "repository": {"full_name": "example-org/unmanaged"},
                "action": "opened",
            }
        ).encode("utf-8")
        h_unmanaged = dict(
            base_headers,
            **{CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload_unmanaged, "secret-1")},
        )
        res_unmanaged = client.post(
            "/webhooks/github", content=payload_unmanaged, headers=h_unmanaged
        )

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
        res_unmanaged.status_code,
        res_nosecret.status_code,
        any("webhook secret" in rec.message.lower() for rec in caplog.records),
    ) == (401, 401, 401, 403, 401, True)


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


def test_multi_concurrency_coalescing_and_multi_repo() -> None:
    """Test 10 concurrent triggers coalesce into one run and multi-repos execute concurrently."""
    settings = _make_settings(
        repos=["example-org/repo1", "example-org/repo2"],
        lanes={LANE: ["intake", "stage"]},
    )
    webhook_secret = "secret-1"

    repo1_blocked = threading.Event()
    repo1_release = threading.Event()
    batches_by_repo: dict[str, list[TriggerBatch]] = {
        "example-org/repo1": [],
        "example-org/repo2": [],
    }
    repo1_concurrency = 0
    max_repo1_concurrency = 0
    concurrency_lock = threading.Lock()

    repo2_done = threading.Event()
    bulk_done = threading.Event()
    repo1_released: list[bool] = []
    repo1_running_beside_repo2: list[int] = []

    def concurrent_job(batch: TriggerBatch) -> None:
        nonlocal repo1_concurrency, max_repo1_concurrency
        if ("poll", "", "") in batch.counts and len(batch.counts) == 1:
            return
        if batch.repo == "example-org/repo1":
            with concurrency_lock:
                repo1_concurrency += 1
                if repo1_concurrency > max_repo1_concurrency:
                    max_repo1_concurrency = repo1_concurrency
            batches_by_repo[batch.repo].append(batch)
            if ("webhook", "issues", "opened") in batch.counts:
                repo1_blocked.set()
                repo1_released.append(repo1_release.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS))
            elif sum(batch.counts.values()) == 10:
                bulk_done.set()
            with concurrency_lock:
                repo1_concurrency -= 1
        else:
            with concurrency_lock:
                repo1_running_beside_repo2.append(repo1_concurrency)
            batches_by_repo[batch.repo].append(batch)
            repo2_done.set()

    app = create_service_app(
        jobs={LANE: concurrent_job}, settings=settings, webhook_secret=webhook_secret
    )

    with TestClient(app) as client:
        # Trigger Repo 1 initial job
        p1 = json.dumps(
            {"repository": {"full_name": "example-org/repo1"}, "action": "opened"}
        ).encode("utf-8")
        h1 = {
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: "r1-init",
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(p1, "secret-1"),
        }
        client.post("/webhooks/github", content=p1, headers=h1)
        assert repo1_blocked.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS) is True

        # While Repo 1 is blocked, trigger Repo 2 (proves no cross-blocking)
        p2 = json.dumps(
            {"repository": {"full_name": "example-org/repo2"}, "action": "labeled"}
        ).encode("utf-8")
        h2 = {
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: "r2-deliv",
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(p2, "secret-1"),
        }
        res_r2 = client.post("/webhooks/github", content=p2, headers=h2)
        # Repo 2's round ran while Repo 1's was still running, not after it ended.
        assert (
            res_r2.status_code,
            repo2_done.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS),
            repo1_running_beside_repo2,
        ) == (202, True, [1])
        assert len(batches_by_repo["example-org/repo2"]) == 1

        # While Repo 1 is still blocked, send 10 concurrent triggers to Repo 1
        for i in range(10):
            p_bulk = json.dumps(
                {"repository": {"full_name": "example-org/repo1"}, "action": "labeled"}
            ).encode("utf-8")
            h_bulk = {
                "Content-Type": "application/json",
                CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
                CONST_GH_WEBHOOK_DELIVERY_HEADER: f"bulk-{i}",
                CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(p_bulk, "secret-1"),
            }
            res_bulk = client.post("/webhooks/github", content=p_bulk, headers=h_bulk)
            assert res_bulk.status_code == 202

        # Release Repo 1
        repo1_release.set()
        assert bulk_done.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS) is True

    assert (len(batches_by_repo["example-org/repo1"]), max_repo1_concurrency, repo1_released) == (
        2,
        1,
        [True],
    )
    coalesced_batch = batches_by_repo["example-org/repo1"][1]
    assert sum(coalesced_batch.counts.values()) == 10


def test_polling_tick_advances_with_injected_fixtures() -> None:
    """Test polling tick loop schedules poll trigger at startup and after interval."""
    settings = _make_settings(repos=["example-org/repo1"], poll_interval=60)
    webhook_secret = "secret-1"
    tick_batches: list[TriggerBatch] = []
    tick_event = threading.Event()
    job_ran = threading.Event()
    sleep_release = asyncio.Event()

    simulated_now = datetime(2026, 10, 4, 12, 0, 0, tzinfo=UTC)

    def fake_clock() -> datetime:
        return simulated_now

    async def fake_sleep(seconds: float) -> None:
        nonlocal simulated_now
        simulated_now += timedelta(seconds=seconds)
        tick_event.set()
        await sleep_release.wait()

    def tick_job(batch: TriggerBatch) -> None:
        tick_batches.append(batch)
        job_ran.set()

    app = create_service_app(
        jobs={LANE: tick_job},
        settings=settings,
        webhook_secret=webhook_secret,
        clock=fake_clock,
        sleep_func=fake_sleep,
    )

    with TestClient(app):
        # The startup tick runs the job on the lane's worker thread at once, and the loop then
        # sleeps an interval. Both are awaited, not timed: a loaded machine overruns any fixed
        # pause before the worker thread is scheduled.
        assert (
            job_ran.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS),
            tick_event.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS),
        ) == (True, True)
        assert tick_batches[0].counts[("poll", "", "")] >= 1


def test_job_error_handling_and_metrics() -> None:
    """Test that job exceptions record jobs_total error metric and allow subsequent runs."""
    settings = _make_settings(repos=["example-org/repo1"], lanes={LANE: ["stage"]})
    webhook_secret = "secret-1"
    should_fail = True

    job_failed = threading.Event()
    job_succeeded = threading.Event()

    def flake_job(batch: TriggerBatch) -> None:
        nonlocal should_fail
        if ("poll", "", "") in batch.counts and len(batch.counts) == 1:
            return
        if should_fail:
            should_fail = False
            job_failed.set()
            raise RuntimeError("Deliberate test failure")
        job_succeeded.set()

    app = create_service_app(
        jobs={LANE: flake_job}, settings=settings, webhook_secret=webhook_secret
    )

    with TestClient(app) as client:
        payload = json.dumps(
            {"repository": {"full_name": "example-org/repo1"}, "action": "labeled"}
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: "deliv-err-1",
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(payload, "secret-1"),
        }
        # Run 1: will fail
        res1 = client.post("/webhooks/github", content=payload, headers=headers)
        assert (res1.status_code, job_failed.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)) == (
            202,
            True,
        )

        # Run 2: will succeed
        h2 = dict(headers, **{CONST_GH_WEBHOOK_DELIVERY_HEADER: "deliv-err-2"})
        res2 = client.post("/webhooks/github", content=payload, headers=h2)
        assert (res2.status_code, job_succeeded.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)) == (
            202,
            True,
        )

    err_count = GLOBAL_METRICS.get_counter_value(
        CONST_SERVICE_METRIC_JOBS,
        labels={"repo": "example-org/repo1", "lane": LANE, "result": "error"},
    )
    succ_count = GLOBAL_METRICS.get_counter_value(
        CONST_SERVICE_METRIC_JOBS,
        labels={"repo": "example-org/repo1", "lane": LANE, "result": "success"},
    )
    # A lane job with no row counts no job: jobs_total counts the rows of a roadmap lane (#3495).
    assert (err_count, succ_count) == (0.0, 0.0)


def test_readyz_and_healthz_lifecycle() -> None:
    """Test /readyz (503 pre-start, 200 ready, 503 draining) and /healthz status."""
    settings = _make_settings(repos=["example-org/repo1"])
    webhook_secret = "secret-1"
    app = create_service_app(settings=settings, webhook_secret=webhook_secret)

    # 1. Prior to startup completion
    client_raw = TestClient(app)
    res_pre_ready = client_raw.get("/readyz")
    assert (res_pre_ready.status_code, res_pre_ready.json()["status"]) == (503, "not_ready")

    # 2. While ready in lifespan
    with TestClient(app) as client:
        res_ready = client.get("/readyz")
        res_health = client.get("/healthz")
        assert (
            res_ready.status_code,
            res_ready.json()["status"],
            res_health.status_code,
            res_health.json()["status"],
        ) == (200, "ready", 200, "healthy")

        # Simulate crash of worker
        worker = app.state.service_manager.workers[("example-org/repo1", LANE)]
        worker._error = RuntimeError("Worker thread died")
        res_unhealthy = client.get("/healthz")
        assert (res_unhealthy.status_code, res_unhealthy.json()["status"]) == (503, "unhealthy")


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
            CONST_SERVICE_METRIC_JOB_START_TIMESTAMP in body,
            CONST_SERVICE_METRIC_QUEUE_DEPTH in body,
        ) == (True, True, True, True, True, True)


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


def test_repo_worker_executes_batch_with_span(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test RepoWorker._execute_batch records tracer span with metadata, triggers, and error attributes."""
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

    now = datetime.now(UTC)
    batch = TriggerBatch(
        repo="example-org/repo1",
        counts={("webhook", "issues", "opened"): 3, ("poll", "", ""): 1},
        first_at=now,
        last_at=now,
    )

    worker = RepoWorker(
        repo="example-org/repo1",
        lane=LANE,
        job_func=lambda b: None,
        clock=lambda: now,
    )
    worker._execute_batch(batch)

    def failing_job(b: TriggerBatch) -> None:
        raise RuntimeError("simulated job failure")

    failing_worker = RepoWorker(
        repo="example-org/repo1",
        lane=LANE,
        job_func=failing_job,
        clock=lambda: now,
    )
    failing_worker._execute_batch(batch)
    tracer.flush()

    spans = [
        span
        for path, payload in sent_payloads
        if path == str(OtlpSignal.TRACES)
        for rs in payload.get("resourceSpans", [])
        for ss in rs.get("scopeSpans", [])
        for span in ss.get("spans", [])
    ]
    assert len(spans) == 2
    span_ok, span_err = spans

    attrs_ok = {
        a["key"]: int(a["value"]["intValue"])
        if "intValue" in a["value"]
        else next(iter(a["value"].values()))
        for a in span_ok["attributes"]
    }
    attrs_err = {
        a["key"]: int(a["value"]["intValue"])
        if "intValue" in a["value"]
        else next(iter(a["value"].values()))
        for a in span_err["attributes"]
    }

    assert (
        span_ok["name"],
        attrs_ok["vcs.owner.name"],
        attrs_ok["vcs.repository.name"],
        attrs_ok["service.lane"],
        attrs_ok["service.triggers"],
        attrs_ok["service.trigger_types"],
        attrs_ok["service.result"],
        span_err["name"],
        attrs_err["vcs.owner.name"],
        attrs_err["vcs.repository.name"],
        attrs_err["service.result"],
        attrs_err["error"],
        attrs_err["error.message"],
    ) == (
        "service.job example-org/repo1",
        "example-org",
        "repo1",
        LANE,
        4,
        2,
        "success",
        "service.job example-org/repo1",
        "example-org",
        "repo1",
        "error",
        True,
        "simulated job failure",
    )


def test_a_batch_holds_the_subjects_of_the_triggers_that_it_coalesces() -> None:
    """Test first for #5553: two triggers with the subjects 12 and 14 and a poll, queued before a
    round, make one batch with both subjects. A later poll alone makes a batch with no subject."""
    batches: list[TriggerBatch] = []
    worker = RepoWorker(
        repo="example-org/repo1",
        lane="refine",
        job_func=batches.append,
        clock=lambda: datetime.now(UTC),
    )
    worker.enqueue("webhook", "issues", "edited", subject=12)
    worker.enqueue("webhook", "issues", "labeled", subject=14)
    worker.enqueue("poll", "", "")
    worker.start()
    first_ended = worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    worker.enqueue("poll", "", "")
    second_ended = worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    worker.stop()

    assert (
        first_ended,
        second_ended,
        worker.join(THREAD_HANDOFF_BOUND_SECONDS),
        [batch.subjects for batch in batches],
    ) == (True, True, True, [frozenset({12, 14}), frozenset()])


def test_a_batch_holds_the_numbers_that_a_delivery_says_left_the_repository() -> None:
    """A delivery `issues` with the action `transferred` or `deleted` says that its issue is no
    issue of the repository now (#7337). The batch names each such number apart from its other
    subjects, so the round of the lane drops the record of that number and of no other."""
    batches: list[TriggerBatch] = []
    worker = RepoWorker(
        repo="example-org/repo1",
        lane="refine",
        job_func=batches.append,
        clock=lambda: datetime.now(UTC),
    )
    worker.enqueue("webhook", "issues", "transferred", subject=12)
    worker.enqueue("webhook", "issues", "labeled", subject=14)
    worker.enqueue("webhook", "issues", "deleted", subject=15)
    worker.enqueue("webhook", "pull_request", "deleted", subject=16)
    worker.start()
    first_ended = worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    worker.enqueue("webhook", "issues", "edited", subject=12)
    second_ended = worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    worker.stop()

    assert (
        first_ended,
        second_ended,
        worker.join(THREAD_HANDOFF_BOUND_SECONDS),
        [(batch.subjects, batch.left) for batch in batches],
    ) == (
        True,
        True,
        True,
        [(frozenset({12, 14, 15, 16}), frozenset({12, 15})), (frozenset({12}), frozenset())],
    )


def test_a_worker_sets_its_lanes_job_start_to_its_own_start_before_its_first_job() -> None:
    """A worker sets the job start of its lane to the time that it starts. A lane of a new pod
    then has a series before its first job, so `RoadmapServiceLaneStalled` fires when the lane
    starts no job for 2 hours (#2505)."""
    started = datetime(2026, 10, 28, 12, 0, tzinfo=UTC)
    worker = RepoWorker(
        repo="example-org/repo1",
        lane="refine",
        job_func=lambda batch: None,
        clock=lambda: started,
    )
    worker.start()
    worker.stop()
    families = {
        family.name: family
        for family in text_string_to_metric_families(GLOBAL_METRICS.export_prometheus_text())
    }
    family = families.get(CONST_SERVICE_METRIC_JOB_START_TIMESTAMP)

    assert (
        worker.join(THREAD_HANDOFF_BOUND_SECONDS),
        [(sample.labels, sample.value) for sample in family.samples] if family else [],
    ) == (
        True,
        [({"lane": "refine", "repo": "example-org/repo1"}, started.timestamp())],
    )


def test_each_batch_exports_its_ai_requests_before_the_workers_next_batch_starts(
    tracer: OTelTelemetryClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Service runs every lane job in one long process, so each batch exports the counters
    it recorded when it ends, also when its job raises, and not only when the pod stops (#1629).
    Each export holds only its batch's delta, so the collector's running total is the sum of the
    requests recorded."""
    metric_exports: list[dict[str, Any]] = []

    def record(signal: OtlpSignal, body: bytes, ct: str) -> bool:
        if signal == OtlpSignal.METRICS:
            metric_exports.append(decode_export(OtlpSignal(signal), body, ct))
        return True

    monkeypatch.setattr(tracer, "export_encoded", record)
    exported_at_start: list[int] = []

    def job(batch: TriggerBatch) -> None:
        exported_at_start.append(len(metric_exports))
        emit(AI_REQUESTS_TOTAL, 1.0, {"operation": "chat", "model": "devops-background"})
        if len(exported_at_start) == 1:
            raise RuntimeError("the round failed after one model call")

    worker = RepoWorker(
        repo="example-org/repo1", lane=LANE, job_func=job, clock=lambda: datetime.now(UTC)
    )
    worker.start()
    for _ in range(2):
        worker.enqueue("webhook", "issues", "opened")
        assert worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    worker.stop()

    assert (
        worker.join(THREAD_HANDOFF_BOUND_SECONDS),
        exported_at_start,
        len(metric_exports),
        [value for _, value in metric_points(metric_exports, AI_REQUESTS_TOTAL.name)],
    ) == (True, [0, 1], 2, [1.0, 1.0])


def test_repo_worker_logs_configuration_errors_without_traceback(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The Service logs a configuration-only failure without a traceback, and every other
    failure with exc_info (#1365)."""
    test_repo = "example-org/traceback-suppression-test"
    test_lane = "status"
    counter_labels = {"repo": test_repo, "lane": test_lane}

    cfg1 = ConfigurationError("missing .github/labels.yml", key="service.repos")
    cfg2 = ConfigurationError("invalid yaml", key="service.repos")

    g_cfg1 = ConfigurationError("labels error 1", key="labels")
    g_cfg1.add_note("intake")
    g_cfg2 = ConfigurationError("labels error 2", key="labels")
    g_cfg2.add_note("metrics")
    cfg_group_err = RoadmapRunError(
        "Roadmap jobs failed: intake, metrics", failed_jobs=("intake", "metrics")
    )
    cfg_group_err.__cause__ = ExceptionGroup("jobs", [g_cfg1, g_cfg2])

    g_mixed1 = ConfigurationError("labels error", key="labels")
    g_mixed1.add_note("intake")
    g_mixed2 = RuntimeError("transient db crash")
    g_mixed2.add_note("metrics")
    mixed_group_err = RoadmapRunError(
        "Roadmap jobs failed: intake, metrics", failed_jobs=("intake", "metrics")
    )
    mixed_group_err.__cause__ = ExceptionGroup("jobs", [g_mixed1, g_mixed2])

    runtime_err = RuntimeError("runner crash")

    stages: list[Any] = [
        cfg1,
        cfg2,
        cfg_group_err,
        mixed_group_err,
        runtime_err,
        "success",
    ]
    stage_idx = 0

    def job(batch: TriggerBatch) -> None:
        nonlocal stage_idx
        item = stages[stage_idx]
        stage_idx += 1
        if isinstance(item, Exception):
            raise item

    err_count_before = GLOBAL_METRICS.get_counter_value(
        CONST_SERVICE_METRIC_JOBS, labels={**counter_labels, "result": "error"}
    )
    success_count_before = GLOBAL_METRICS.get_counter_value(
        CONST_SERVICE_METRIC_JOBS, labels={**counter_labels, "result": "success"}
    )

    worker = RepoWorker(
        repo=test_repo,
        lane=test_lane,
        job_func=job,
        clock=lambda: datetime.now(UTC),
    )
    worker.start()
    with caplog.at_level(logging.WARNING, logger="devops_cli.server.service"):
        for _ in range(6):
            worker.enqueue("poll", "", "")
            assert worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    worker.stop()
    assert worker.join(THREAD_HANDOFF_BOUND_SECONDS)

    records = [
        r
        for r in caplog.records
        if r.name == "devops_cli.server.service" and r.levelno >= logging.WARNING
    ]
    assert len(records) == 5
    assert all(r.levelno == logging.ERROR for r in records)
    assert all(getattr(r, "repo", None) == test_repo for r in records)
    assert all(getattr(r, "lane", None) == test_lane for r in records)
    assert all(getattr(r, "result", None) == "error" for r in records)

    # First 3 are configuration-only: no exc_info
    assert records[0].exc_info is None
    assert records[1].exc_info is None
    assert records[2].exc_info is None

    # Next 2 are unexpected: exc_info present
    assert bool(records[3].exc_info) is True
    assert bool(records[4].exc_info) is True

    # Check metrics
    err_count_after = GLOBAL_METRICS.get_counter_value(
        CONST_SERVICE_METRIC_JOBS, labels={**counter_labels, "result": "error"}
    )
    success_count_after = GLOBAL_METRICS.get_counter_value(
        CONST_SERVICE_METRIC_JOBS, labels={**counter_labels, "result": "success"}
    )
    # The worker counts no job: jobs_total counts the rows of a roadmap lane (#3495).
    assert err_count_after - err_count_before == 0.0
    assert success_count_after - success_count_before == 0.0

    # JsonLogFormatter formatting
    formatter = JsonLogFormatter()
    formatted_1 = json.loads(formatter.format(records[0]))
    assert "exception" not in formatted_1

    formatted_4 = json.loads(formatter.format(records[3]))
    assert "exception" in formatted_4
    assert "intake" in formatted_4["exception"]
    assert "metrics" in formatted_4["exception"]


@pytest.mark.parametrize("scoped", [True, False], ids=["scoped update", "round"])
def test_a_round_that_a_shared_state_outage_ends_is_held_and_counts_no_round_failure(
    scoped: bool,
) -> None:
    """A Valkey outage is no failed round of its job: the round result is `held` and no round
    failure counts (#10638)."""
    repo = f"example-org/outage-{'scoped' if scoped else 'round'}"
    labels = {"repo": repo, "lane": "status"}
    outage = SharedStateUnavailableError("valkey-roadmap does not answer")

    def scoped_update() -> None:
        raise outage

    def job(batch: TriggerBatch) -> None:
        raise outage

    before = GLOBAL_METRICS.get_counter_value(CONST_SERVICE_METRIC_ROUND_FAILURES, labels=labels)
    worker = RepoWorker(repo=repo, lane="status", job_func=job, clock=lambda: datetime.now(UTC))
    worker.start()
    if scoped:
        worker.enqueue_scoped(scoped_update)
    else:
        worker.enqueue("poll", "", "")
    assert worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    worker.stop()
    assert worker.join(THREAD_HANDOFF_BOUND_SECONDS)

    last = worker.last_round
    assert last is not None
    failures = GLOBAL_METRICS.get_counter_value(CONST_SERVICE_METRIC_ROUND_FAILURES, labels=labels)
    assert (failures - before, last.result) == (0.0, "held")


@pytest.mark.parametrize("scoped", [True, False], ids=["scoped update", "round"])
def test_a_round_that_the_stop_of_the_service_ends_counts_as_stopped_and_logs_no_error(
    caplog: pytest.LogCaptureFixture, scoped: bool
) -> None:
    """A scoped update or a round that ends on a request the stopping Service refused is no
    error: its result is `stopped`, and the Service logs no error line (#3493). The round wraps
    the stop in the group of the failed jobs, as `run_due_jobs` does."""
    repo = f"example-org/stop-{'scoped' if scoped else 'round'}"
    labels = {"repo": repo, "lane": "status"}
    stop = stop_error()
    failed = RoadmapRunError("Roadmap jobs failed: stage", failed_jobs=("stage",))
    failed.__cause__ = ExceptionGroup("jobs", [stop])

    def scoped_update() -> None:
        raise stop

    def job(batch: TriggerBatch) -> None:
        raise failed

    def counted(result: str) -> float:
        return GLOBAL_METRICS.get_counter_value(
            CONST_SERVICE_METRIC_JOBS, labels={**labels, "result": result}
        )

    before = (counted("stopped"), counted("error"))
    failures_before = GLOBAL_METRICS.get_counter_value(
        CONST_SERVICE_METRIC_ROUND_FAILURES, labels=labels
    )
    worker = RepoWorker(repo=repo, lane="status", job_func=job, clock=lambda: datetime.now(UTC))
    worker.start()
    with caplog.at_level(logging.INFO, logger="devops_cli.server.service"):
        if scoped:
            worker.enqueue_scoped(scoped_update)
        else:
            worker.enqueue("poll", "", "")
        assert worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    worker.stop()
    assert worker.join(THREAD_HANDOFF_BOUND_SECONDS)

    last = worker.last_round
    assert last is not None
    # The worker counts no job of a round: jobs_total counts the rows of a roadmap lane (#3495).
    # A round that the stop ends is no round failure either (#3666).
    failures = GLOBAL_METRICS.get_counter_value(CONST_SERVICE_METRIC_ROUND_FAILURES, labels=labels)
    assert (
        counted("stopped") - before[0],
        counted("error") - before[1],
        failures - failures_before,
        last.result,
    ) == (0.0, 0.0, 0.0, "stopped")
    assert [r.levelno for r in caplog.records if r.name == "devops_cli.server.service"] == [
        logging.INFO
    ]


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


def test_a_budget_refusal_holds_every_repositorys_rounds_until_the_reset(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Repository A's round is refused by a GraphQL read. Until 5 s after the reset no round
    starts, B's included, though triggers arrive for both 10 minutes before the reset and 4 s
    after it, past the 0.72-2.07 s GitHub took to report the new window (#1364). Then each runs
    one round holding all of them. The wait is logged once."""
    start = RESET - timedelta(minutes=20)
    with time_machine.travel(start, tick=False) as traveller:
        rounds, clock = _Rounds(_refuse_read, {REPO_A: 1}), _Clock(start, traveller)
        with caplog.at_level(logging.INFO, logger="devops_cli.server.service"):
            manager = _service({LANE: rounds}, clock)
            _trigger(manager, REPO_A)
            refused = rounds.wait(1, manager)
            held: list[bool] = []
            for now in (RESET - timedelta(minutes=10), RESET + timedelta(seconds=4)):
                clock.now = now
                _trigger(manager, REPO_A, REPO_B)
                held.append(rounds.held(manager))
            clock.now = RESUME
            resumed = rounds.wait(2, manager)
            asyncio.run(manager.drain_and_stop())
    assert (refused, held, resumed, rounds.triggers(), _wait_lines(caplog)) == (
        [REPO_A],
        [True, True],
        [REPO_A, REPO_B],
        {REPO_A: [1, 2], REPO_B: [2]},
        [WAIT_LINE.format(repo=REPO_A)],
    )


def test_every_worker_refused_for_one_reset_logs_one_wait_line(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Both repositories' rounds are refused for the same reset: one line. A's next round,
    refused for the next hour's reset, logs its own."""
    resets = iter([RESET, RESET, RESET + timedelta(hours=1)])
    # A refusal holds every round that has not started yet, so the first two refusals wait until
    # both repositories' rounds have started; otherwise the first could hold the other's round.
    both_started = threading.Barrier(2, timeout=THREAD_HANDOFF_BOUND_SECONDS)

    def refuse() -> None:
        reset = next(resets)
        if reset == RESET:
            both_started.wait()
        _refuse_read(reset)

    start = RESET - timedelta(minutes=20)
    with time_machine.travel(start, tick=False) as traveller:
        rounds = _Rounds(refuse, {REPO_A: 2, REPO_B: 1})
        clock = _Clock(start, traveller)
        with caplog.at_level(logging.INFO, logger="devops_cli.server.service"):
            manager = _service({LANE: rounds}, clock)
            _trigger(manager, REPO_A, REPO_B)
            first = rounds.wait(2, manager)
            clock.now = RESUME
            _trigger(manager, REPO_A)
            second = rounds.wait(1, manager)
            asyncio.run(manager.drain_and_stop())
    assert (
        both_started.broken,
        first,
        second,
        [line.split(",")[0] for line in _wait_lines(caplog)],
    ) == (
        False,
        [REPO_A, REPO_B],
        [REPO_A],
        [
            "No repository starts a Service round before 2026-10-08T13:00:05+00:00",
            "No repository starts a Service round before 2026-10-08T14:00:05+00:00",
        ],
    )


@pytest.mark.parametrize(
    "error",
    [
        GitHubRateLimitError(
            "Rate limit state for subcommand 'core' is in an unknown or broken state",
            details={"reset_epoch": str(RESET.timestamp())},
        ),
        GitHubRateLimitError(
            "GitHub reported the core reset well before the local clock",
            details={
                "reported_reset": "2026-10-08T13:00:00Z",
                "local_clock": "2026-10-08T13:01:00Z",
                "gap_seconds": "60.00",
            },
        ),
        GitHubRateLimitError(
            "GitHub's rate limit answer has no core resource",
            details={"reported_resources": "graphql, search"},
        ),
        RoadmapRunError("Roadmap jobs failed: intake", failed_jobs=("intake",)),
        RuntimeError("model down"),
    ],
    ids=["rate-limiter-state", "clocks-disagree", "resource-unreported", "job-failure", "other"],
)
def test_an_error_that_names_no_reset_holds_no_round(
    error: Exception, caplog: pytest.LogCaptureFixture
) -> None:
    """The rate limiter's own errors carry `reset_epoch`, or #1364's `reported_reset`,
    `local_clock`, `gap_seconds` and `reported_resources`, never a refusal's reset, and a job that
    failed for another reason carries none: B's round runs at once, and nothing is logged."""

    def fail() -> None:
        raise error

    rounds, clock = _Rounds(fail, {REPO_A: 1}), _Clock(RESET - timedelta(minutes=20))
    with caplog.at_level(logging.INFO, logger="devops_cli.server.service"):
        manager = _service({LANE: rounds}, clock)
        _trigger(manager, REPO_A)
        refused = rounds.wait(1, manager)
        _trigger(manager, REPO_B)
        ran = rounds.wait(1, manager)
        asyncio.run(manager.drain_and_stop())
    assert (refused, ran, _wait_lines(caplog)) == ([REPO_A], [REPO_B], [])


def test_a_refusal_whose_reset_has_passed_holds_no_round(caplog: pytest.LogCaptureFixture) -> None:
    """A refusal read while GitHub still reports the window that just ended names a reset more
    than the bound behind the clock: nothing is held, and B's round runs at once."""
    rounds = _Rounds(_refuse_read, {REPO_A: 1})
    clock = _Clock(RESUME + timedelta(seconds=1))
    with caplog.at_level(logging.INFO, logger="devops_cli.server.service"):
        manager = _service({LANE: rounds}, clock)
        _trigger(manager, REPO_A)
        refused = rounds.wait(1, manager)
        _trigger(manager, REPO_B)
        ran = rounds.wait(1, manager)
        asyncio.run(manager.drain_and_stop())
    assert (refused, ran, _wait_lines(caplog)) == ([REPO_A], [REPO_B], [])


@pytest.mark.parametrize("scoped", [True, False], ids=["scoped update", "round"])
def test_a_round_that_fails_before_its_rows_counts_one_round_failure(scoped: bool) -> None:
    """A round whose job raises an error before any row runs adds 1 to the round failure counter
    with its repository and lane, and no job counter grows, so the alert of a lane that fails
    before its rows sees it (#3666)."""
    repo = f"example-org/fail-{'scoped' if scoped else 'round'}"
    labels = {"repo": repo, "lane": "status"}

    def failing() -> None:
        raise RuntimeError("the roadmap store is unavailable")

    before = GLOBAL_METRICS.get_counter_value(CONST_SERVICE_METRIC_ROUND_FAILURES, labels=labels)
    worker = RepoWorker(
        repo=repo, lane="status", job_func=lambda _batch: failing(), clock=lambda: datetime.now(UTC)
    )
    worker.start()
    if scoped:
        worker.enqueue_scoped(failing)
    else:
        worker.enqueue("poll", "", "")
    assert worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    worker.stop()
    assert worker.join(THREAD_HANDOFF_BOUND_SECONDS)

    failures = GLOBAL_METRICS.get_counter_value(CONST_SERVICE_METRIC_ROUND_FAILURES, labels=labels)
    assert failures - before == 1.0


def test_a_drain_during_a_pause_stops_the_workers_without_running_the_held_rounds() -> None:
    """A rollout during a pause doesn't wait out the drain timeout for rounds the pause
    holds: the drain completes cleanly, the workers stop, and the held rounds never run;
    the next pod's start-up poll reads the changes they were for."""
    start = RESET - timedelta(minutes=20)
    with time_machine.travel(start, tick=False) as traveller:
        rounds, clock = _Rounds(_refuse_read, {REPO_A: 1}), _Clock(start, traveller)
        manager = _service({LANE: rounds}, clock)
        _trigger(manager, REPO_A)
        rounds.wait(1, manager)
        _trigger(manager, REPO_A, REPO_B)
        drained = asyncio.run(manager.drain_and_stop())
    assert (
        drained,
        [w.is_alive() for w in manager.workers.values()],
        rounds.triggers(),
    ) == (True, [False, False], {REPO_A: [1], REPO_B: []})


def _drain_in_thread(manager: ServiceManager) -> tuple[threading.Thread, list[bool]]:
    """Start the stop of `manager` in a thread of its own, as SIGTERM starts it in the pod; the
    list gets its result."""
    drained: list[bool] = []
    thread = threading.Thread(
        target=lambda: drained.append(asyncio.run(manager.drain_and_stop())), daemon=True
    )
    thread.start()
    return thread, drained


def test_a_drain_lets_the_round_in_flight_end_and_starts_no_new_round() -> None:
    """On SIGTERM the round in flight runs on to its end within the drain wait, and it can read
    that the Service stops. No round starts for the trigger that came during it: the next pod's
    first poll reads its changes (#4485)."""
    started, release = threading.Event(), threading.Event()
    rounds: list[int] = []
    released: list[bool] = []
    stopping: list[bool] = []

    def job(batch: TriggerBatch) -> None:
        rounds.append(sum(batch.counts.values()))
        started.set()
        released.append(release.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS))
        stopping.append(service_stopping())

    manager = _service({LANE: job}, _Clock(RESET))
    _trigger(manager, REPO_A)
    assert started.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)
    _trigger(manager, REPO_A)
    thread, drained = _drain_in_thread(manager)
    assert wait_until(service_stopping)
    release.set()
    thread.join(THREAD_HANDOFF_BOUND_SECONDS)

    worker = manager.workers[(REPO_A, LANE)]
    last = worker.last_round
    assert (drained, rounds, released, stopping, last.result if last else None) == (
        [True],
        [1],
        [True],
        [True],
        "success",
    )


def test_a_round_still_in_flight_after_the_drain_wait_ends_at_its_next_github_request(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When the drain wait is over, the budget refuses each GitHub request, also one the window
    has room for. The round ends at its next request through the stop path, so its worker counts
    it as stopped, not as an error (#4485)."""
    started, given_up = threading.Event(), threading.Event()
    refused: list[str] = []
    manager: ServiceManager

    def job(_batch: TriggerBatch) -> None:
        started.set()
        while not given_up.is_set():
            try:
                assert manager.windows is not None
                manager.windows.admit()
            except ServiceStoppingError as exc:
                refused.append(exc.message)
                raise
            given_up.wait(timeout=0.01)

    manager = _service({LANE: job}, _Clock(RESET), drain_seconds=0)
    _trigger(manager, REPO_A)
    assert started.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)
    with caplog.at_level(logging.INFO):
        thread, drained = _drain_in_thread(manager)
        thread.join(THREAD_HANDOFF_BOUND_SECONDS)
    given_up.set()

    last = manager.workers[(REPO_A, LANE)].last_round
    cut_lines = [r for r in caplog.records if r.getMessage().startswith("The drain wait of 0 s")]
    assert (drained, refused, last.result if last else None, len(cut_lines)) == (
        [True],
        [MESSAGES.serve.budget_cut],
        "stopped",
        1,
    )


def test_a_pause_reader_that_fails_holds_nothing_and_the_worker_carries_on(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The time a failed round names can't be read: a warning names the class, nothing is held,
    and the worker that ran the round lives on to run its next one, as B's runs at once."""

    def unreadable(_exc: Exception) -> datetime | None:
        raise ValueError("no reset in this error")

    rounds = _Rounds(_refuse_read, {REPO_A: 1})
    clock = _Clock(RESET - timedelta(minutes=20))
    with caplog.at_level(logging.INFO, logger="devops_cli.server.service"):
        manager = _service({LANE: rounds}, clock, unreadable)
        _trigger(manager, REPO_A)
        refused = rounds.wait(1, manager)
        _trigger(manager, REPO_A, REPO_B)
        ran = rounds.wait(2, manager)
        alive = [worker.is_alive() for worker in manager.workers.values()]
        asyncio.run(manager.drain_and_stop())
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert (refused, ran, alive, warnings, _wait_lines(caplog)) == (
        [REPO_A],
        [REPO_A, REPO_B],
        [True, True],
        [
            f"Could not read the time the failed Service round for {REPO_A} names, so no round "
            "waits for it: ValueError: no reset in this error"
        ],
        [],
    )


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


def test_a_webhook_runs_the_status_lane_while_the_model_lanes_round_is_blocked() -> None:
    """The model lane's start-up round blocks on a slow model. A routed webhook still runs a
    status-lane round at once, and the triggers that arrive meanwhile wait as one model-lane batch,
    which runs once the model answers. Each lane runs one round at a time, and each trigger counts
    once for the repository, whatever the lanes."""
    status_lane = "stage"
    lanes = _Lanes((status_lane, MODEL_LANE))
    app = _lanes_app(lanes)
    deliveries = [("issues", "labeled"), ("issues", "unlabeled"), ("issues", "unlabeled")]
    with TestClient(app) as client:
        workers = app.state.service_manager.workers
        status, model = workers[(REPO_A, status_lane)], workers[(REPO_A, MODEL_LANE)]
        assert lanes.model_started.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)
        statuses = [
            _post(client, event, action, f"lane-{n}")
            for n, (event, action) in enumerate(deliveries)
        ]
        status_done, model_blocked = (
            status.wait_active(THREAD_HANDOFF_BOUND_SECONDS),
            model.is_active(),
        )
        lanes.model_answers.set()
        model_done = model.wait_active(THREAD_HANDOFF_BOUND_SECONDS)
    labeled = ("webhook", "issues", "labeled")
    triggers = {
        source: GLOBAL_METRICS.get_counter_value(
            CONST_SERVICE_METRIC_TRIGGERS, labels={"repo": REPO_A, "source": source}
        )
        for source in ("poll", "webhook")
    }
    assert (
        statuses,
        status_done,
        model_blocked,
        lanes.model_released,
        model_done,
        any(labeled in batch.counts for batch in lanes.batches[status_lane]),
        sum(sum(batch.counts.values()) for batch in lanes.batches[status_lane]),
        [batch.counts for batch in lanes.batches[MODEL_LANE]],
        lanes.most_at_once,
        triggers,
    ) == (
        [202, 202, 202],
        True,
        True,
        True,
        True,
        True,
        4,
        [
            {("poll", "", ""): 1},
            {labeled: 1, ("webhook", "issues", "unlabeled"): 2},
        ],
        {status_lane: 1, MODEL_LANE: 1},
        {"poll": 1.0, "webhook": 3.0},
    )


def test_metrics_show_a_stalled_model_lane_by_its_queue_depth() -> None:
    """While the model lane's round is blocked with a trigger waiting behind it, /metrics shows
    the model lane's queue depth at 1 and the status lane's at 0, and each lane's rounds under
    its own label."""
    status_lane = "stage"
    lanes = _Lanes((status_lane, MODEL_LANE))
    app = _lanes_app(lanes)
    with TestClient(app) as client:
        status = app.state.service_manager.workers[(REPO_A, status_lane)]
        assert lanes.model_started.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)
        _post(client, "issues", "labeled", "stalled-1")
        assert status.wait_active(THREAD_HANDOFF_BOUND_SECONDS)
        exported = client.get("/metrics").text.splitlines()
        lanes.model_answers.set()
    repo = f'repo="{REPO_A}"'

    def exported_as(metric: str, labels: str) -> bool:
        return any(line.startswith(f"{metric}{{{labels}}} ") for line in exported)

    assert (
        f'{CONST_SERVICE_METRIC_QUEUE_DEPTH}{{lane="{MODEL_LANE}",{repo}}} 1.0' in exported,
        f'{CONST_SERVICE_METRIC_QUEUE_DEPTH}{{lane="{status_lane}",{repo}}} 0.0' in exported,
        exported_as(CONST_SERVICE_METRIC_JOBS, f'lane="{status_lane}",{repo},result="success"'),
        exported_as(CONST_SERVICE_METRIC_JOB_SECONDS, f'lane="{status_lane}",{repo}'),
        exported_as(CONST_SERVICE_METRIC_JOB_START_TIMESTAMP, f'lane="{MODEL_LANE}",{repo}'),
        exported_as(CONST_SERVICE_METRIC_JOBS, f'lane="{MODEL_LANE}",{repo},result="success"'),
        lanes.model_released,
    ) == (True, True, False, True, True, False, True)


def test_a_budget_refusal_in_the_model_lane_holds_the_status_lane_too() -> None:
    """Both lanes spend the machine account's one GraphQL budget: the model lane's refused round
    holds the status lane's next round through the shared pause until 5 s after the reset, and
    then each lane runs one round with the trigger that waited (#1400)."""
    status = _Rounds(lambda: None, {})
    status_started_first: list[bool] = []

    def refuse_once_the_status_lane_started() -> None:
        # A refusal holds every round that has not started yet, so it waits until the status
        # lane's first round has started; otherwise it could hold that round too.
        status_started_first.append(wait_until(lambda: bool(status.batches[REPO_A])))
        _refuse_read()

    start = RESET - timedelta(minutes=20)
    with time_machine.travel(start, tick=False) as traveller:
        model = _Rounds(refuse_once_the_status_lane_started, {REPO_A: 1})
        clock = _Clock(start, traveller)
        manager = _service({STATUS_LANE: status, MODEL_LANE: model}, clock)
        _trigger(manager, REPO_A)
        first = (status.wait(1, manager), model.wait(1, manager))
        clock.now = RESET - timedelta(minutes=10)
        _trigger(manager, REPO_A)
        held = (status.held(manager), model.held(manager))
        clock.now = RESUME
        resumed = (status.wait(1, manager), model.wait(1, manager))
        asyncio.run(manager.drain_and_stop())
    assert (
        status_started_first,
        first,
        held,
        resumed,
        status.triggers(),
        model.triggers(),
    ) == (
        [True],
        ([REPO_A], [REPO_A]),
        (True, True),
        ([REPO_A], [REPO_A]),
        {REPO_A: [1, 1], REPO_B: []},
        {REPO_A: [1, 1], REPO_B: []},
    )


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
    """Whether every worker has run what was enqueued for it. A scoped update enqueues its wake
    on other workers while its own worker is active, so a worker that the first pass found idle
    can get a trigger after it: the second pass waits for those triggers too (#5553)."""
    workers = app.state.service_manager.workers.values()
    return all(
        worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS) for _ in range(2) for worker in workers
    )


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


@pytest.mark.parametrize("event", ["issues"])
@pytest.mark.parametrize("action", ["labeled", "closed"])
def test_the_roadmap_consumer_takes_the_events_its_jobs_read_into_all_three_lanes(
    event: str, action: str
) -> None:
    """Each non-scoped webhook event reaches only the lanes whose rows declare its batch key:
    `labeled` wakes `stage` and `refine`, while `closed` wakes `stage` alone, and `metrics` and
    `intake` stay idle (#1534, #4660, #5555)."""
    lanes = _unblocked_lanes((STATUS_LANE, "stage", TRIAGE_LANE, MODEL_LANE))
    app = _lanes_app(lanes)
    with TestClient(app) as client:
        payload = _event_payload(action, issue={"number": 42})
        response = _github_post(client, event, payload, f"roadmap-{action}")
        settled = _lanes_settled(app)
    key = ("webhook", event, action)
    assert (response.status_code, response.json(), settled, _webhook_keys(lanes)) == (
        202,
        {"status": "accepted"},
        True,
        {
            STATUS_LANE: [],
            "stage": [key],
            TRIAGE_LANE: [],
            MODEL_LANE: [key] * (action == "labeled"),
        },
    )


def test_a_webhook_trigger_names_the_issue_of_its_delivery_as_its_subject() -> None:
    """Test first for #5553: a delivery about issue 42 reaches its routed lanes as a trigger
    whose subject is 42, leaving unrelated lanes idle (#5555)."""
    lanes = _unblocked_lanes()
    app = _lanes_app(lanes)
    with TestClient(app) as client:
        payload = _event_payload("labeled", issue={"number": 42})
        response = _github_post(client, "issues", payload, "subject-1")
        settled = _lanes_settled(app)
    assert (response.status_code, settled, _subjects(lanes)) == (
        202,
        True,
        {STATUS_LANE: set(), TRIAGE_LANE: set(), MODEL_LANE: {42}},
    )


@pytest.mark.parametrize("action", ["opened", "edited", "reopened"])
def test_a_subscribed_issues_delivery_runs_its_scoped_update_and_queues_no_full_round(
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


def test_a_scoped_update_reads_every_issue_through_the_snapshot_in_the_state_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Test first for #3670: the store of a scoped update reads every issue through the listing
    snapshot that the Service keeps in its state directory, and the update keeps its records
    beside it. The local file sits under the shared tier of the process (#4668)."""
    snapshots: list[SnapshotStore | None] = []
    data_dirs: list[Any] = []

    def store(repo: str, *, listing: IncrementalListing | None = None, **_: Any) -> RoadmapStore:
        snapshots.append(None if listing is None else listing.snapshots)
        return InMemoryRoadmapStore()

    def fake_scoped(delivery: Any, store: Any, **kwargs: Any) -> Any:
        data_dirs.append(kwargs.get("data_dir"))
        return None

    install_roadmap_store(store)
    monkeypatch.setattr("devops_cli.roadmap.run.run_scoped_update", fake_scoped)
    state_dir = tmp_path / "roadmap"
    app = create_service_app(
        jobs=_unblocked_lanes((STATUS_LANE, "watch", MODEL_LANE)).jobs(),
        settings=_make_settings(repos=[REPO_A]),
        webhook_secret="secret-1",
        state_dir=state_dir,
    )
    with TestClient(app) as client:
        payload = _event_payload("synchronize", pull_request={"number": 42})
        response = _github_post(client, "pull_request", payload, "scoped-listing")
        settled = _lanes_settled(app)

    assert (response.status_code, settled, snapshots, data_dirs) == (
        202,
        True,
        [TieredSnapshotStore(FileSnapshotStore(state_dir / "listing"))],
        [tmp_path],
    )


ALTERNATIVES_LANE = "alternatives"


def _internal_keys(lanes: _Lanes) -> dict[str, list[tuple[str, str, str]]]:
    """The internal trigger keys each lane's rounds ran (#9817)."""
    return {
        lane: [key for batch in batches for key in batch.counts if key[0] == "internal"]
        for lane, batches in lanes.batches.items()
    }


@pytest.mark.parametrize("action", ["opened", "reopened"])
def test_an_urgent_placement_wakes_the_alternatives_lane_with_the_internal_key(
    action: str, monkeypatch: pytest.MonkeyPatch, roadmap_store: Any
) -> None:
    """A scoped update that reports `placed_urgent=True` enqueues the internal key of a placement
    on the alternatives lane after the settle time (#9817)."""
    monkeypatch.setattr(
        "devops_cli.roadmap.run.run_scoped_update",
        lambda delivery, store, **kwargs: JobOutcome(placed_urgent=True),
    )
    monkeypatch.setattr(
        "devops_cli.server.routes.webhooks.CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS", 0
    )
    lanes = _unblocked_lanes((STATUS_LANE, "watch", MODEL_LANE, ALTERNATIVES_LANE))
    app = _lanes_app(lanes)
    with TestClient(app) as client:
        response = _github_post(
            client,
            "pull_request",
            _event_payload(action, pull_request={"number": 42}),
            f"urgent-{action}",
        )
        assert wait_until(lambda: bool(_internal_keys(lanes)[ALTERNATIVES_LANE]))
        settled = _lanes_settled(app)
    assert (response.status_code, settled, _webhook_keys(lanes), _internal_keys(lanes)) == (
        202,
        True,
        {STATUS_LANE: [], "watch": [], MODEL_LANE: [], ALTERNATIVES_LANE: []},
        {
            STATUS_LANE: [],
            "watch": [],
            MODEL_LANE: [],
            ALTERNATIVES_LANE: [CONST_ROADMAP_URGENT_PLACED_KEY],
        },
    )
    assert _subjects(lanes)[ALTERNATIVES_LANE] == {42}


def test_an_urgent_placement_waits_for_the_settle_time_before_it_wakes_a_lane(
    monkeypatch: pytest.MonkeyPatch, roadmap_store: Any
) -> None:
    """The wake of a placement is a timer of the settle time: until it ends, the alternatives
    lane has no trigger (#9817)."""
    monkeypatch.setattr(
        "devops_cli.roadmap.run.run_scoped_update",
        lambda delivery, store, **kwargs: JobOutcome(placed_urgent=True),
    )
    delays: list[float] = []

    def record_delay(self: ServiceManager, delay: float, *args: Any, **kwargs: Any) -> bool:
        delays.append(delay)
        return True

    monkeypatch.setattr(ServiceManager, "enqueue_trigger_after", record_delay)
    lanes = _unblocked_lanes((STATUS_LANE, "watch", MODEL_LANE, ALTERNATIVES_LANE))
    app = _lanes_app(lanes)
    with TestClient(app) as client:
        _github_post(
            client,
            "pull_request",
            _event_payload("opened", pull_request={"number": 42}),
            "urgent-delay",
        )
        _lanes_settled(app)
    assert (delays, _internal_keys(lanes)[ALTERNATIVES_LANE]) == (
        [CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS],
        [],
    )


def test_a_placement_of_another_priority_wakes_no_lane(
    monkeypatch: pytest.MonkeyPatch, roadmap_store: Any
) -> None:
    monkeypatch.setattr(
        "devops_cli.roadmap.run.run_scoped_update",
        lambda delivery, store, **kwargs: JobOutcome(),
    )
    delays: list[float] = []

    def record_delay(self: ServiceManager, delay: float, *args: Any, **kwargs: Any) -> bool:
        delays.append(delay)
        return True

    monkeypatch.setattr(ServiceManager, "enqueue_trigger_after", record_delay)
    lanes = _unblocked_lanes((STATUS_LANE, "watch", MODEL_LANE, ALTERNATIVES_LANE))
    app = _lanes_app(lanes)
    with TestClient(app) as client:
        _github_post(
            client, "pull_request", _event_payload("opened", pull_request={"number": 42}), "other"
        )
        _lanes_settled(app)
    assert (delays, _webhook_keys(lanes)) == (
        [],
        {STATUS_LANE: [], "watch": [], MODEL_LANE: [], ALTERNATIVES_LANE: []},
    )


def test_the_waker_of_the_app_enqueues_the_trigger_of_a_round_on_a_lane() -> None:
    """A round wakes another lane of its repository through the waker that the app binds to its
    manager (#9817)."""
    lanes = _unblocked_lanes((STATUS_LANE, MODEL_LANE))
    waker = LaneWaker()
    app = create_service_app(
        jobs=lanes.jobs(),
        settings=_make_settings(repos=[REPO_A]),
        webhook_secret="secret-1",
        waker=waker,
    )
    with TestClient(app):
        waker.wake(REPO_A, CONST_ROADMAP_URGENT_CHECKED_KEY, [MODEL_LANE])
        assert wait_until(lambda: bool(_internal_keys(lanes)[MODEL_LANE]))
    assert _internal_keys(lanes) == {
        STATUS_LANE: [],
        MODEL_LANE: [CONST_ROADMAP_URGENT_CHECKED_KEY],
    }


def test_a_timer_trigger_reaches_the_lane_after_its_delay_and_a_stop_cancels_it() -> None:
    """`enqueue_trigger_after` enqueues the trigger on the lane when the delay ends, and the stop
    of the manager cancels the timers that did not end (#9817)."""
    lanes = _unblocked_lanes((STATUS_LANE, ALTERNATIVES_LANE))
    app = _lanes_app(lanes)
    with TestClient(app):
        manager = app.state.service_manager
        key = CONST_ROADMAP_URGENT_PLACED_KEY
        assert manager.enqueue_trigger_after(0, REPO_A, *key, lane=ALTERNATIVES_LANE, subject=7)
        assert wait_until(lambda: bool(_internal_keys(lanes)[ALTERNATIVES_LANE]))
        assert manager.enqueue_trigger_after(3600, REPO_A, *key, lane=ALTERNATIVES_LANE)
        assert len(manager.pending_timers()) == 1
    assert (_internal_keys(lanes)[ALTERNATIVES_LANE], manager.pending_timers()) == ([key], ())


def test_a_wake_reaches_the_rows_that_share_the_lane_of_the_scoped_update(
    monkeypatch: pytest.MonkeyPatch, roadmap_store: Any
) -> None:
    """With `service.lanes` `{ops: [watch, stage]}`, a closed pull request runs the scoped `watch`
    update on `ops` and wakes `ops` because `stage` shares it (#4414, #5553)."""
    action = "closed"
    monkeypatch.setattr(
        "devops_cli.roadmap.run.run_scoped_update",
        lambda delivery, store, **kwargs: JobOutcome(),
    )
    lanes = _unblocked_lanes((STATUS_LANE, "ops"))
    app = create_service_app(
        jobs=lanes.jobs(),
        settings=_make_settings(repos=[REPO_A], lanes={"ops": ["watch", "stage"]}),
        webhook_secret="secret-1",
    )
    with TestClient(app) as client:
        response = _github_post(
            client,
            "pull_request",
            _event_payload(action, pull_request={"number": 42}),
            f"shared-{action}",
        )
        settled = _lanes_settled(app)
    key = ("webhook", "pull_request", action)
    assert (response.status_code, settled, _webhook_keys(lanes), _subjects(lanes)) == (
        202,
        True,
        {STATUS_LANE: [], "ops": [key]},
        {STATUS_LANE: set(), "ops": {42}},
    )


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (
            _event_payload("labeled", issue={"number": 42}),
            {
                STATUS_LANE: [],
                TRIAGE_LANE: [],
                MODEL_LANE: [("webhook", "issues", "labeled")],
            },
        ),
        (
            _event_payload("opened"),
            {
                STATUS_LANE: [],
                TRIAGE_LANE: [("webhook", "issues", "opened")],
                MODEL_LANE: [],
            },
        ),
    ],
)
def test_an_unscopeable_delivery_keeps_the_whole_round_hint(
    payload: dict[str, Any], expected: dict[str, list[tuple[str, str, str]]]
) -> None:
    """An issues event without an issue number, or with an action not in SCOPED_UPDATES, routes
    only to the lanes whose rows declare its batch key (#1534, #5555)."""
    lanes = _unblocked_lanes()
    app = _lanes_app(lanes)
    with TestClient(app) as client:
        response = _github_post(client, "issues", payload, "unscoped-1")
        settled = _lanes_settled(app)
    assert (response.status_code, response.json(), settled, _webhook_keys(lanes)) == (
        202,
        {"status": "accepted"},
        True,
        expected,
    )


def test_a_scoped_update_failure_records_error_and_pauses(
    monkeypatch: pytest.MonkeyPatch, roadmap_store: Any
) -> None:
    """A scoped update that fails records an error metric, error span status, and pauses the lane."""

    def boom_scoped(delivery: Any, store: Any, **kwargs: Any) -> Any:
        raise RuntimeError("scoped boom")

    monkeypatch.setattr("devops_cli.roadmap.run.run_scoped_update", boom_scoped)

    lanes = _unblocked_lanes((STATUS_LANE, "watch", MODEL_LANE))
    app = _lanes_app(lanes)
    with TestClient(app) as client:
        payload = _event_payload("synchronize", pull_request={"number": 42})
        response = _github_post(client, "pull_request", payload, "scoped-err")
        settled = _lanes_settled(app)

    assert (response.status_code, response.json(), settled) == (
        202,
        {"status": "accepted"},
        True,
    )


def test_enqueue_scoped_unmanaged_repo_or_unknown_lane() -> None:
    """enqueue_scoped returns False for an unmanaged repository or an unknown lane."""
    app = _lanes_app(_unblocked_lanes())
    mgr = app.state.service_manager

    def dummy() -> None:
        pass

    assert mgr.enqueue_scoped("example-org/unmanaged", TRIAGE_LANE, dummy) is False
    assert mgr.enqueue_scoped(REPO_A, "nonexistent-lane", dummy) is False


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


def test_ready_label_delivery_routes_only_to_batch_key_lanes() -> None:
    """A signed `issues.labeled` delivery with `status/ready` enqueues only the lanes whose
    `batch_keys` declare `issues.labeled`, leaving unrelated lanes idle (#5555)."""
    lanes = _unblocked_lanes((STATUS_LANE, "implement", "stage", TRIAGE_LANE, MODEL_LANE))
    app = _lanes_app(lanes)
    with TestClient(app) as client:
        payload = _event_payload(
            "labeled",
            issue={"number": 42},
            label={"name": "status/ready"},
        )
        response = _github_post(client, "issues", payload, "ready-labeled-1")
        settled = _lanes_settled(app)
    key = ("webhook", "issues", "labeled")
    assert (response.status_code, settled, _webhook_keys(lanes), _subjects(lanes)) == (
        202,
        True,
        {
            STATUS_LANE: [],
            "implement": [key],
            "stage": [key],
            TRIAGE_LANE: [],
            MODEL_LANE: [key],
        },
        {
            STATUS_LANE: set(),
            "implement": {42},
            "stage": {42},
            TRIAGE_LANE: set(),
            MODEL_LANE: {42},
        },
    )


def test_non_scoped_issue_closed_never_enqueues_with_lane_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A non-scoped `issues.closed` delivery enqueues every routed trigger with an explicit `lane`
    and never passes `lane=None` (#5555)."""
    lanes = _unblocked_lanes((STATUS_LANE, "implement", "stage", TRIAGE_LANE, MODEL_LANE))
    app = _lanes_app(lanes)
    seen_lanes: list[str | None] = []
    real_enqueue = ServiceManager.enqueue_trigger

    def spy_enqueue(
        self: ServiceManager,
        repo: str,
        source: str,
        event: str,
        action: str,
        *,
        lane: str | None = None,
        subject: int | None = None,
    ) -> bool:
        if source == "webhook":
            seen_lanes.append(lane)
        return real_enqueue(self, repo, source, event, action, lane=lane, subject=subject)

    monkeypatch.setattr(ServiceManager, "enqueue_trigger", spy_enqueue)
    with TestClient(app) as client:
        response = _github_post(
            client, "issues", _event_payload("closed", issue={"number": 42}), "closed-route-1"
        )
        settled = _lanes_settled(app)

    assert (response.status_code, settled, seen_lanes, None in seen_lanes) == (
        202,
        True,
        ["implement", "stage"],
        False,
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


def test_the_app_bots_event_is_refused_by_the_roadmap_consumer_alone() -> None:
    """The roadmap consumer refuses the App bot's own writes, and the refusal is its own:
    a consumer subscribed beside it still receives the event, while neither lane runs a round for
    it. Another sender's event reaches the recorder and each routed lane."""
    lanes = _unblocked_lanes(("stage", "implement", MODEL_LANE))
    received: list[tuple[str, str, str]] = []
    manager = ServiceManager(
        config=_make_settings(repos=[REPO_A]).service,
        webhook_secret="secret-1",
        jobs=lanes.jobs(),
        clock=lambda: datetime.now(UTC),
        sleep_func=asyncio.sleep,
    )
    app = FastAPI()
    app.include_router(
        create_webhook_router(
            manager,
            [_recording_consumer(frozenset({"issues"}), received), roadmap_consumer(manager)],
        )
    )
    for worker in manager.workers.values():
        worker.start()
    try:
        with TestClient(app) as client:
            answers = [
                _github_post(client, "issues", _event_payload("labeled"), "shared-1"),
                _github_post(
                    client,
                    "issues",
                    _event_payload("closed", sender="BOT-ACCOUNT[bot]"),
                    "shared-2",
                ),
            ]
        settled = all(
            worker.wait_active(THREAD_HANDOFF_BOUND_SECONDS) for worker in manager.workers.values()
        )
    finally:
        asyncio.run(manager.drain_and_stop())
    key = ("webhook", "issues", "labeled")
    assert (
        [(answer.status_code, answer.json()) for answer in answers],
        received,
        settled,
        _webhook_keys(lanes),
    ) == (
        [(202, {"status": "accepted"})] * 2,
        [(REPO_A, "issues", "labeled"), (REPO_A, "issues", "closed")],
        True,
        {"stage": [key], "implement": [key], MODEL_LANE: [key]},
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


def test_an_idle_repository_polls_at_the_idle_interval() -> None:
    idle = IdleRepos()
    idle.update("example-org/repo1", True)
    now = [datetime(2026, 11, 14, 12, tzinfo=UTC)]
    manager = _idle_manager(idle, now)

    manager._poll()
    first = _pending(manager)
    now[0] += timedelta(seconds=599)
    manager._poll()
    second = _pending(manager)
    now[0] += timedelta(seconds=1)
    manager._poll()

    assert (first, second, _pending(manager)) == (1, 1, 2)


def test_a_busy_repository_polls_at_the_normal_interval() -> None:
    now = [datetime(2026, 11, 14, 12, tzinfo=UTC)]
    manager = _idle_manager(IdleRepos(), now, poll_interval=300)

    manager._poll()
    first = _pending(manager)
    now[0] += timedelta(seconds=300)
    manager._poll()

    assert (first, _pending(manager)) == (1, 2)


def test_a_webhook_clears_the_idle_state_and_enqueues_at_once() -> None:
    idle = IdleRepos()
    idle.update("example-org/repo1", True)
    now = [datetime(2026, 11, 14, 12, tzinfo=UTC)]
    manager = _idle_manager(idle, now)

    manager.enqueue_trigger("example-org/repo1", "webhook", "issues", "opened")

    assert (idle.is_idle("example-org/repo1"), _pending(manager)) == (False, 1)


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


def test_a_round_span_names_its_repository_with_the_vcs_attributes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A round span of `Example-Org/Repo1` carries the casefolded VCS attributes of its repository
    and no `service.repo` (#4576)."""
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
    now = datetime.now(UTC)
    batch = TriggerBatch(
        repo="Example-Org/Repo1",
        counts={("poll", "", ""): 1},
        first_at=now,
        last_at=now,
    )
    worker = RepoWorker(
        repo="Example-Org/Repo1", lane=LANE, job_func=lambda b: None, clock=lambda: now
    )

    worker._execute_batch(batch)
    tracer.flush()

    span = sent_payloads[0][1]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    attrs = plain_attributes(span["attributes"])
    assert (
        attrs.get("vcs.provider.name"),
        attrs.get("vcs.owner.name"),
        attrs.get("vcs.repository.name"),
        "service.repo" in attrs,
    ) == ("github", "example-org", "repo1", False)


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
