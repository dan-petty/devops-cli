"""The roadmap Service and webhook router share windows, holds, halts and delivery marks (#4563).

Two ServiceManagers on one FakeServer stand for two pods of one GitHub App installation. Each
request goes through RequestWindows (with no 304 refund), round start reads SharedState.round_hold
and records the halt and clock skew gauges, delivery marks go through DeliveryMarks, and a store
outage stops normal rounds with exit 75 after at most 60 seconds while the router answers 202 and
the implement deadline lane runs.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import threading
import time
from datetime import UTC, datetime
from typing import Any

import pytest
from fakeredis import FakeServer
from fastapi.testclient import TestClient

from devops_cli.config.constants import (
    CONST_SERVICE_METRIC_CLOCK_SKEW_SECONDS,
    CONST_SERVICE_METRIC_HALTED,
    CONST_SERVICE_METRIC_SENTINEL_MISSING,
    CONST_SERVICE_SOURCE_POLL,
)
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig, Settings
from devops_cli.exceptions import (
    GitHubUnauthenticatedError,
    ServiceStoppingError,
    SharedStateUnavailableError,
)
from devops_cli.github.rate_limiter import GitHubRateLimiter, count_request
from devops_cli.roadmap.shared_state import (
    SENTINEL_KEY,
    DeliveryMarks,
    RequestLimits,
    RequestWindows,
    SharedState,
)
from devops_cli.server.routes.webhooks import WebhookConsumer, WebhookProviderName
from devops_cli.server.service import (
    ServiceManager,
    TriggerBatch,
    create_service_app,
)
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.valkey.cache import ValkeyCacheTier
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.valkey import valkey_client_on
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until

REPO = "example-org/repo1"
INSTALLATION = "42"
WEBHOOK_SECRET = "test-webhook-secret-4563"


@pytest.fixture(autouse=True)
def _reset_metrics() -> Any:
    GLOBAL_METRICS.reset()
    yield
    GLOBAL_METRICS.reset()


@pytest.fixture
def server() -> FakeServer:
    store = FakeServer(server_type="valkey")
    assert SharedState(valkey_client_on(store), INSTALLATION).write_sentinel()
    return store


def _config(
    *,
    per_hour: int = 100,
    content_per_minute: int = 60,
    content_per_hour: int = 400,
) -> ServiceConfig:
    return ServiceConfig(
        repos=[REPO],
        github_app=GitHubAppConfig(
            app_id=1001, installation_ids={"example-org": int(INSTALLATION)}, slug="bot-account"
        ),
        github_requests_per_hour=per_hour,
        github_content_requests_per_minute=content_per_minute,
        github_content_requests_per_hour=content_per_hour,
    )


def _signed_headers(body: bytes, delivery: str, event: str = "issues") -> dict[str, str]:
    sig = "sha256=" + hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return {
        "Content-Type": "application/json",
        "X-GitHub-Event": event,
        "X-GitHub-Delivery": delivery,
        "X-Hub-Signature-256": sig,
    }


def _issue_payload() -> bytes:
    return json.dumps(
        {
            "action": "opened",
            "repository": {"full_name": REPO},
            "issue": {"number": 7, "labels": []},
        }
    ).encode()


def test_content_window_settings_have_safe_defaults() -> None:
    cfg = ServiceConfig()
    assert 0 < cfg.github_content_requests_per_minute <= 80
    assert 0 < cfg.github_content_requests_per_hour <= 500


def test_service_admits_requests_through_shared_windows_without_304_refund(
    server: FakeServer, clock: ClockFake
) -> None:
    client = valkey_client_on(server)
    windows = RequestWindows(
        client,
        INSTALLATION,
        RequestLimits(per_hour=3, content_per_minute=2, content_per_hour=4),
        sleep=clock.sleep,
    )
    state = SharedState(client, INSTALLATION, clock=lambda: datetime.now(UTC).timestamp())
    manager = ServiceManager(
        config=_config(per_hour=3, content_per_minute=2, content_per_hour=4),
        jobs={"intake": lambda _batch: None},
        shared_state=state,
        windows=windows,
        delivery_marks=DeliveryMarks(ValkeyCacheTier(client)),
    )
    limiter = GitHubRateLimiter(persist_path=None, min_interval=0.0, mutation_min_interval=0.0)
    limiter.update_quota("core", limit=5000, remaining=4999, reset_epoch=time.time() + 3600)
    asyncio.run(manager.start())
    try:
        limiter.acquire("core", is_mutation=False)
        count_request("core", "GET", 304, {"repo": REPO, "row": "intake"})
        limiter.acquire("core", is_mutation=True)
        limiter.acquire("core", is_mutation=True)
        # 304 kept its place: all 3 hourly slots and both per-minute content slots are spent.
        assert (windows.spent(content=False), windows.spent(content=True)) == (3, 2)
    finally:
        asyncio.run(manager.drain_and_stop())


def test_wait_until_does_not_shift_fake_clock_while_polling(clock: ClockFake) -> None:
    """Polling with `wait_until` under `ClockFake` yields without advancing simulated wall time
    or racing `SharedState.clock_skew` (#9481)."""
    before = datetime.now(UTC).timestamp()
    polls = 0

    def ready() -> bool:
        nonlocal polls
        polls += 1
        return polls >= 5

    assert wait_until(ready)
    assert (datetime.now(UTC).timestamp(), clock.waits) == (before, [])


def test_graphql_hold_and_halt_share_across_services_and_update_gauges(
    server: FakeServer, clock: ClockFake
) -> None:
    now = datetime.now(UTC)
    reset = datetime.fromtimestamp(int(now.timestamp()) + 120, UTC)
    first_client = valkey_client_on(server)
    second_client = valkey_client_on(server)
    first_state = SharedState(
        first_client, INSTALLATION, clock=lambda: datetime.now(UTC).timestamp()
    )
    second_state = SharedState(
        second_client, INSTALLATION, clock=lambda: datetime.now(UTC).timestamp() + 30.0
    )

    ran: list[str] = []
    second = ServiceManager(
        config=_config(),
        jobs={"intake": lambda batch: ran.append(batch.repo)},
        shared_state=second_state,
        windows=RequestWindows(second_client, INSTALLATION, RequestLimits(100, 60, 400)),
        delivery_marks=DeliveryMarks(ValkeyCacheTier(second_client)),
    )
    first_state.hold_graphql(reset)
    asyncio.run(second.start())
    try:
        second.enqueue_trigger(REPO, "webhook", "issues", "opened")
        assert wait_until(
            lambda: (
                GLOBAL_METRICS.get_gauge_value(CONST_SERVICE_METRIC_CLOCK_SKEW_SECONDS) is not None
            ),
            THREAD_HANDOFF_BOUND_SECONDS,
        )
        assert second.pause.holds()
        assert ran == []
        clock.shift(121)
        assert wait_until(lambda: len(ran) == 1, THREAD_HANDOFF_BOUND_SECONDS)
        skew = GLOBAL_METRICS.get_gauge_value(CONST_SERVICE_METRIC_CLOCK_SKEW_SECONDS)
        assert skew is not None
        assert abs(skew - 30.0) < 1.0
        halted_before = GLOBAL_METRICS.get_gauge_value(
            CONST_SERVICE_METRIC_HALTED, labels={"installation": INSTALLATION}
        )
        assert halted_before == 0.0
    finally:
        asyncio.run(second.drain_and_stop())

    # A halt written by one service persists across a restarted service and reports gauge 1.
    first_state.halt('{"repo": "example-org/repo1", "kind": "GitHubUnauthenticatedError"}')
    restarted_ran: list[str] = []
    restarted = ServiceManager(
        config=_config(),
        jobs={"intake": lambda batch: restarted_ran.append(batch.repo)},
        shared_state=SharedState(
            valkey_client_on(server), INSTALLATION, clock=lambda: datetime.now(UTC).timestamp()
        ),
        windows=RequestWindows(valkey_client_on(server), INSTALLATION, RequestLimits(100, 60, 400)),
        delivery_marks=DeliveryMarks(ValkeyCacheTier(valkey_client_on(server))),
        identity_refused=lambda exc: isinstance(exc, GitHubUnauthenticatedError),
    )
    asyncio.run(restarted.start())
    try:
        restarted.enqueue_trigger(REPO, "webhook", "issues", "opened")
        assert wait_until(
            lambda: (
                GLOBAL_METRICS.get_gauge_value(
                    CONST_SERVICE_METRIC_HALTED, labels={"installation": INSTALLATION}
                )
                == 1.0
            ),
            THREAD_HANDOFF_BOUND_SECONDS,
        )
        assert restarted_ran == []
    finally:
        asyncio.run(restarted.drain_and_stop())


def test_delivery_marks_deduplicate_across_routers_and_skip_failed_consumer(
    server: FakeServer,
) -> None:
    delivered: list[str] = []
    should_fail = {"value": False}

    def deliver(repo: str, event: str, action: str) -> None:
        if should_fail["value"]:
            raise RuntimeError("consumer boom")
        delivered.append(f"{repo}:{event}:{action}")

    consumer = WebhookConsumer(
        name="roadmap",
        provider=WebhookProviderName.GITHUB,
        events=frozenset({"issues"}),
        deliver=deliver,
    )
    settings = Settings(service=_config())
    app_one = create_service_app(
        jobs={"intake": lambda _batch: None},
        settings=settings,
        webhook_secret=WEBHOOK_SECRET,
        consumers=(consumer,),
        shared_state=SharedState(valkey_client_on(server), INSTALLATION),
        windows=RequestWindows(valkey_client_on(server), INSTALLATION, RequestLimits(100, 60, 400)),
        delivery_marks=DeliveryMarks(ValkeyCacheTier(valkey_client_on(server))),
    )
    app_two = create_service_app(
        jobs={"intake": lambda _batch: None},
        settings=settings,
        webhook_secret=WEBHOOK_SECRET,
        consumers=(consumer,),
        shared_state=SharedState(valkey_client_on(server), INSTALLATION),
        windows=RequestWindows(valkey_client_on(server), INSTALLATION, RequestLimits(100, 60, 400)),
        delivery_marks=DeliveryMarks(ValkeyCacheTier(valkey_client_on(server))),
    )
    payload = _issue_payload()
    with TestClient(app_one) as c1, TestClient(app_two) as c2:
        r1 = c1.post("/webhooks/github", content=payload, headers=_signed_headers(payload, "del-1"))
        r2 = c2.post("/webhooks/github", content=payload, headers=_signed_headers(payload, "del-1"))
        should_fail["value"] = True
        r3 = c1.post("/webhooks/github", content=payload, headers=_signed_headers(payload, "del-2"))

    assert (r1.status_code, r2.status_code, r2.json(), r3.status_code, delivered) == (
        202,
        200,
        {"status": "duplicate"},
        500,
        [f"{REPO}:issues:opened"],
    )
    checker = valkey_client_on(server)
    assert checker.execute("EXISTS", DeliveryMarks.key("del-2", "roadmap")) == 0


def test_valkey_down_stops_round_with_exit_75_while_router_returns_202_and_deadline_runs(
    server: FakeServer, cluster: Any
) -> None:
    """An `issues` delivery makes the `roadmap-intake` unit through the Kubernetes API, which needs
    no Valkey, so the router answers 202. A poll trigger starts the rounds of the lanes (#4567)."""
    normal_ran: list[str] = []
    deadline_ran: list[str] = []
    wait_calls: list[float] = []

    def _sleep(seconds: float) -> None:
        wait_calls.append(seconds)

    client = valkey_client_on(server)
    state = SharedState(client, INSTALLATION)
    windows = RequestWindows(client, INSTALLATION, RequestLimits(100, 60, 400))
    marks = DeliveryMarks(ValkeyCacheTier(client))
    settings = Settings(service=_config())

    app = create_service_app(
        jobs={
            "intake": lambda batch: normal_ran.append(batch.repo),
            "implement_deadline": lambda batch: deadline_ran.append(batch.repo),
        },
        settings=settings,
        webhook_secret=WEBHOOK_SECRET,
        shared_state=state,
        windows=windows,
        delivery_marks=marks,
        shared_state_wait_seconds=2.0,
        shared_state_sleep=_sleep,
    )
    server.connected = False
    payload = _issue_payload()
    with TestClient(app) as http:
        resp = http.post(
            "/webhooks/github", content=payload, headers=_signed_headers(payload, "del-down")
        )
        manager: ServiceManager = app.state.service_manager
        assert manager.enqueue_trigger(REPO, CONST_SERVICE_SOURCE_POLL, "", "")
        assert wait_until(lambda: len(deadline_ran) == 1, THREAD_HANDOFF_BOUND_SECONDS)
        intake_worker = manager.workers[(REPO, "intake")]
        assert wait_until(
            lambda: intake_worker.last_round is not None or not intake_worker.is_alive(),
            THREAD_HANDOFF_BOUND_SECONDS,
        )
        assert isinstance(intake_worker.last_error, SharedStateUnavailableError)
        assert intake_worker.last_error.exit_code == 75
        assert normal_ran == []
        assert sum(wait_calls) <= 60.0
    assert resp.status_code == 202


def test_missing_sentinel_fails_closed_and_sets_sentinel_gauge(server: FakeServer) -> None:
    client = valkey_client_on(server)
    client.execute("DEL", SENTINEL_KEY)
    ran: list[str] = []
    manager = ServiceManager(
        config=_config(),
        jobs={"intake": lambda batch: ran.append(batch.repo)},
        shared_state=SharedState(client, INSTALLATION),
        windows=RequestWindows(client, INSTALLATION, RequestLimits(100, 60, 400)),
        delivery_marks=DeliveryMarks(ValkeyCacheTier(client)),
    )
    asyncio.run(manager.start())
    try:
        manager.enqueue_trigger(REPO, "webhook", "issues", "opened")
        worker = manager.workers[(REPO, "intake")]
        assert wait_until(
            lambda: isinstance(worker.last_error, SharedStateUnavailableError),
            THREAD_HANDOFF_BOUND_SECONDS,
        )
        assert worker.last_error is not None
        assert worker.last_error.exit_code == 75
        assert ran == []
        assert GLOBAL_METRICS.get_gauge_value(CONST_SERVICE_METRIC_SENTINEL_MISSING) == 1.0
    finally:
        asyncio.run(manager.drain_and_stop())


def test_drain_and_stop_cuts_shared_windows_so_in_flight_request_raises(
    server: FakeServer,
) -> None:
    client = valkey_client_on(server)
    windows = RequestWindows(client, INSTALLATION, RequestLimits(100, 60, 400))
    entered = threading.Event()
    caught: list[Exception] = []

    def slow_job(_batch: TriggerBatch) -> None:
        entered.set()
        windows._cut.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)
        try:
            windows.admit()
        except Exception as exc:  # noqa: BLE001
            caught.append(exc)

    manager = ServiceManager(
        config=_config(),
        jobs={"intake": slow_job},
        shared_state=SharedState(client, INSTALLATION),
        windows=windows,
        delivery_marks=DeliveryMarks(ValkeyCacheTier(client)),
        drain_seconds=0.05,
        cut_seconds=1.0,
    )
    asyncio.run(manager.start())
    manager.enqueue_trigger(REPO, "webhook", "issues", "opened")
    assert entered.wait(timeout=THREAD_HANDOFF_BOUND_SECONDS)
    asyncio.run(manager.drain_and_stop())
    assert len(caught) == 1
    assert isinstance(caught[0], ServiceStoppingError)
