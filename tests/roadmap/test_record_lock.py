"""Shared Valkey job record lock tests (#4564)."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from collections.abc import Callable
from typing import Any

import pytest
from fakeredis import FakeServer

from devops_cli.exceptions.roadmap import RoadmapRunError, SharedStateUnavailableError
from devops_cli.exceptions.valkey import ValkeyConnectionError
from devops_cli.github.rate_limiter import GitHubRateLimiter, set_request_gate
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.record_lock import (
    RECORD_LOCK_KIND,
    RECORD_LOCK_RENEW_INTERVAL_SECONDS,
    RECORD_LOCK_TIMEOUT_SECONDS,
    acquire_record_lock,
    record_lock_key,
    run_renewal_loop,
)
from devops_cli.roadmap.shared_state import RequestLimits, RequestWindows, SharedState
from devops_cli.roadmap.stores import github_store as github_store_mod
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.roadmap.stores.store import (
    ItemField,
    RefineRecordKey,
    StageRecordKey,
    split_record,
)
from devops_cli.valkey.cache import (
    ValkeyCacheTier,
    install_roadmap_state_tier,
    reset_roadmap_state_tier,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.valkey import valkey_client_on
from tests.support.roadmap_github_store import REPO, read, seeded
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS


@pytest.fixture
def valkey_store() -> FakeServer:
    """In-memory Valkey server seeded with the roadmap sentinel."""
    server = FakeServer(server_type="valkey")
    SharedState(valkey_client_on(server), "4564").write_sentinel()
    return server


@pytest.fixture(autouse=True)
def _clean_state_tier() -> Any:
    yield
    reset_roadmap_state_tier()
    set_request_gate(None)


def test_valkey_client_lock_uses_pool_and_maps_connection_error(valkey_store: FakeServer) -> None:
    """ValkeyClient.lock builds a lock over the client pool and raises ValkeyConnectionError."""
    client = valkey_client_on(valkey_store)
    key = record_lock_key(REPO, 4564)
    lock = client.lock(key, timeout=RECORD_LOCK_TIMEOUT_SECONDS, thread_local=False)

    assert lock.valkey.connection_pool is client.connection_pool
    assert lock.acquire(blocking=False) is True
    assert lock.owned() is True
    assert lock.extend(RECORD_LOCK_TIMEOUT_SECONDS, replace_ttl=True) is True
    lock.release()
    assert lock.owned() is False

    valkey_store.connected = False
    with pytest.raises(ValkeyConnectionError, match="Failed to connect") as raised:
        lock.acquire(blocking=False)
    assert raised.value.error_code == "VALKEY_CONNECTION_ERROR"


def test_record_lock_key_uses_reporef_and_holds_60s_ttl_without_process_lock(
    valkey_store: FakeServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With roadmap.state.url set, a record writer takes the Valkey lock (60 s TTL) before GET
    and does not acquire `_JOB_RECORD_LOCK`."""
    client = valkey_client_on(valkey_store)
    install_roadmap_state_tier(ValkeyCacheTier(client))
    expected_key = RepoRef(REPO).valkey_key(RECORD_LOCK_KIND, "7")

    class _ForbiddenLock:
        def __enter__(self) -> None:
            raise AssertionError("_JOB_RECORD_LOCK must not be acquired when Valkey lock is active")

        def __exit__(self, *args: Any) -> None:
            return None

    monkeypatch.setattr(github_store_mod, "_JOB_RECORD_LOCK", _ForbiddenLock())

    github, store = seeded(i7=("type/bug", "priority/p2-medium", "status/new"))
    item = read(store, 7)

    observed_during_get: list[tuple[bool, int]] = []
    real_runner = store._runner

    def observing_runner(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if args == ["api", f"repos/{REPO}/issues/7"] and not observed_during_get:
            exists = client.get(expected_key) is not None
            ttl = int(client.execute("TTL", expected_key))
            observed_during_get.append((exists, ttl))
        return real_runner(args, **kwargs)

    store._runner = observing_runner
    store.set_marks(item, {RefineRecordKey.NEXT_STEP: "ready"})

    assert observed_during_get
    exists, ttl = observed_during_get[0]
    assert exists is True
    assert 1 <= ttl <= RECORD_LOCK_TIMEOUT_SECONDS
    assert client.get(expected_key) is None
    assert split_record(github.body(7))[1][RefineRecordKey.NEXT_STEP.value] == "ready"
    # No record body or due mark is stored in Valkey.
    assert client.keys("roadmap:v1:lock:record:*") == []


def test_two_writers_take_turns_and_keep_both_marks(
    valkey_store: FakeServer, clock: ClockFake
) -> None:
    """Two writers with separate ValkeyClients on one server take turns; both marks stay."""
    github, seed_store = seeded(i7=("type/bug", "priority/p2-medium", "status/new"))
    base_runner = seed_store._runner

    first_in_get = threading.Event()
    allow_first_patch = threading.Event()
    order: list[str] = []
    order_lock = threading.Lock()

    def make_runner(
        writer_name: str, hold: bool
    ) -> Callable[..., subprocess.CompletedProcess[str]]:
        def runner(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            if args == ["api", f"repos/{REPO}/issues/7"]:
                with order_lock:
                    order.append(f"{writer_name}:get")
                if hold and not first_in_get.is_set():
                    first_in_get.set()
                    assert allow_first_patch.wait(THREAD_HANDOFF_BOUND_SECONDS)
            elif "-X" in args and "PATCH" in args:
                with order_lock:
                    order.append(f"{writer_name}:patch")
            return base_runner(args, **kwargs)

        return runner

    store_a = GitHubRoadmapStore(
        REPO, runner=make_runner("a", hold=True), state_client=valkey_client_on(valkey_store)
    )
    store_b = GitHubRoadmapStore(
        REPO, runner=make_runner("b", hold=False), state_client=valkey_client_on(valkey_store)
    )
    item = read(seed_store, 7)

    errors: list[BaseException] = []

    def run_a() -> None:
        try:
            store_a.set_marks(item, {RefineRecordKey.NEXT_STEP: "ready"})
        except BaseException as exc:  # noqa: BLE001 — record thread failure for test assertion
            errors.append(exc)

    t_a = threading.Thread(target=run_a)

    def finish_first_writer() -> None:
        allow_first_patch.set()
        t_a.join(timeout=THREAD_HANDOFF_BOUND_SECONDS)

    t_a.start()
    assert first_in_get.wait(THREAD_HANDOFF_BOUND_SECONDS)
    # Writer B polls the lock through the faked clock, and its first wait ends writer A, so the
    # hand-off does not depend on the speed of the host. A writer B that never waits had no lock
    # to wait for: it writes while writer A is still held in its GET.
    clock.after_each_sleep(finish_first_writer)
    try:
        store_b.set_marks(item, {StageRecordKey.BRANCH: "feat/7-test"})
    finally:
        finish_first_writer()

    assert errors == []
    assert len(clock.waits) == 1
    assert order.index("a:patch") < order.index("b:get")

    _, record = split_record(github.body(7))
    assert record[RefineRecordKey.NEXT_STEP.value] == "ready"
    assert record[StageRecordKey.BRANCH.value] == "feat/7-test"


def test_renewal_loop_extends_every_20s_and_stops_at_release(clock: ClockFake) -> None:
    """Advancing a fake clock by 90 s records extend(60, replace_ttl=True) at 20, 40, 60, 80 s."""
    calls: list[tuple[float, int, bool]] = []
    stop = threading.Event()
    start_time = time.time()

    class _StubLock:
        def extend(self, additional_time: float, *, replace_ttl: bool = False) -> bool:
            calls.append((round(time.time() - start_time, 1), int(additional_time), replace_ttl))
            return True

    def fake_wait(event: threading.Event, interval: float) -> bool:
        if event.is_set():
            return True
        elapsed = time.time() - start_time
        if elapsed + interval > 90.0:
            clock.shift(90.0 - elapsed)
            event.set()
            return True
        clock.shift(interval)
        return event.is_set()

    run_renewal_loop(
        _StubLock(),
        stop,
        interval=RECORD_LOCK_RENEW_INTERVAL_SECONDS,
        timeout=RECORD_LOCK_TIMEOUT_SECONDS,
        wait=fake_wait,
    )

    assert calls == [
        (20.0, 60, True),
        (40.0, 60, True),
        (60.0, 60, True),
        (80.0, 60, True),
    ]
    # After release (stop set), another loop iteration makes no call.
    run_renewal_loop(
        _StubLock(),
        stop,
        interval=RECORD_LOCK_RENEW_INTERVAL_SECONDS,
        timeout=RECORD_LOCK_TIMEOUT_SECONDS,
        wait=fake_wait,
    )
    assert len(calls) == 4


def test_lost_lock_stops_patch_and_raises_roadmap_run_error(valkey_store: FakeServer) -> None:
    """Deleting the lock key before PATCH prevents the PATCH and raises RoadmapRunError."""
    client = valkey_client_on(valkey_store)
    key = record_lock_key(REPO, 7)
    github, store = seeded(i7=("type/bug", "priority/p2-medium", "status/new"))
    store._state_client = client
    item = read(store, 7)
    before_body = github.body(7)
    real_runner = store._runner
    patches: list[list[str]] = []

    def deleting_runner(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if "-X" in args and "PATCH" in args:
            patches.append(args)
        result = real_runner(args, **kwargs)
        if args == ["api", f"repos/{REPO}/issues/7"]:
            # Simulate lock loss after GET and before PATCH.
            client.delete(key)
        return result

    store._runner = deleting_runner

    with pytest.raises(RoadmapRunError, match="lock"):
        store.set_marks(item, {RefineRecordKey.NEXT_STEP: "ready"})

    assert patches == []
    assert github.body(7) == before_body


def test_admit_runs_before_taking_record_lock(valkey_store: FakeServer, clock: ClockFake) -> None:
    """While waiting on a full RequestWindows, the server holds no record lock key."""
    limits = RequestLimits(per_hour=10, content_per_minute=1, content_per_hour=10)
    windows = RequestWindows(valkey_client_on(valkey_store), "4564", limits, sleep=clock.sleep)
    # Fill the 1/minute content window so the next content admit must wait.
    windows.admit(content=True)

    lock_client = valkey_client_on(valkey_store)
    expected_key = record_lock_key(REPO, 7)
    observed_lock_during_wait: list[str | None] = []

    original_sleep = windows._sleep

    def observing_sleep(seconds: float) -> None:
        observed_lock_during_wait.append(lock_client.get(expected_key))
        original_sleep(seconds)

    windows._sleep = observing_sleep
    set_request_gate(windows.admit)

    github, store = seeded(i7=("type/bug", "priority/p2-medium", "status/new"))
    store._state_client = lock_client
    item = read(store, 7)

    # Also prove GitHubRateLimiter.acquire consumes the pre-admitted slots without double-admit.
    limiter = GitHubRateLimiter(min_interval=0.0, mutation_min_interval=0.0)
    limiter.update_quota("core", remaining=4900, limit=5000, reset_epoch=time.time() + 3600)
    real_runner = store._runner

    def paced_runner(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        is_mut = "-X" in args and "PATCH" in args
        limiter.acquire("core", is_mutation=is_mut)
        return real_runner(args, **kwargs)

    store._runner = paced_runner
    store.set_field(item, ItemField.STATUS, "Ready")

    assert observed_lock_during_wait
    assert all(val is None for val in observed_lock_during_wait)
    assert split_record(github.body(7))[1]["Status"] == "Ready"


def test_outage_fails_closed_with_exit_75_and_no_patch(
    valkey_store: FakeServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When Valkey is disconnected, record writes raise SharedStateUnavailableError (exit 75),
    send no PATCH, and take no `_JOB_RECORD_LOCK`."""
    client = valkey_client_on(valkey_store)
    install_roadmap_state_tier(ValkeyCacheTier(client))

    class _ForbiddenLock:
        def __enter__(self) -> None:
            raise AssertionError("_JOB_RECORD_LOCK must not be acquired on Valkey outage")

        def __exit__(self, *args: Any) -> None:
            return None

    monkeypatch.setattr(github_store_mod, "_JOB_RECORD_LOCK", _ForbiddenLock())

    github, store = seeded(i7=("type/bug", "priority/p2-medium", "status/new"))
    item = read(store, 7)
    calls_before = len(github.calls)

    valkey_store.connected = False
    with pytest.raises(SharedStateUnavailableError) as raised:
        store.set_marks(item, {RefineRecordKey.NEXT_STEP: "ready"})

    assert raised.value.exit_code == 75
    assert len(github.calls) == calls_before


def test_no_state_url_uses_process_lock_and_sends_patch(monkeypatch: pytest.MonkeyPatch) -> None:
    """With no roadmap.state.url, record writers use `_JOB_RECORD_LOCK` and send PATCH."""
    install_roadmap_state_tier(None)
    entered = 0
    real_lock = threading.Lock()

    class _CountingLock:
        def __enter__(self) -> None:
            nonlocal entered
            real_lock.acquire()
            entered += 1

        def __exit__(self, *args: Any) -> None:
            real_lock.release()

    monkeypatch.setattr(github_store_mod, "_JOB_RECORD_LOCK", _CountingLock())

    github, store = seeded(i7=("type/bug", "priority/p2-medium", "status/new"))
    store.write_issue_body(7, "Updated prose body")

    assert entered == 1
    assert "Updated prose body" in github.body(7)


def test_read_back_repair_stays_under_valkey_lock(valkey_store: FakeServer) -> None:
    """Read-back repair (#4555) still repairs a dropped mark when the Valkey lock is active."""
    client = valkey_client_on(valkey_store)
    install_roadmap_state_tier(ValkeyCacheTier(client))

    github, store = seeded(i7=("type/bug", "priority/p2-medium", "status/new"))
    item = read(store, 7)
    real_runner = store._runner
    dropped_once = False

    def dropping_runner(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        nonlocal dropped_once
        if "-X" in args and "PATCH" in args and not dropped_once:
            dropped_once = True
            # Drop the mark on the first PATCH to trigger #4555 read-back repair.
            payload = json.loads(kwargs.get("input") or "{}")
            payload["body"] = 'Body\n\n<!-- devops-roadmap-record {"Status": "New"} -->'
            return real_runner(args, **{**kwargs, "input": json.dumps(payload)})
        return real_runner(args, **kwargs)

    store._runner = dropping_runner
    store.set_fields(item, {ItemField.STATUS: "Ready"})

    assert dropped_once is True
    assert split_record(github.body(7))[1]["Status"] == "Ready"


def test_acquire_record_lock_rejects_invalid_repo(valkey_store: FakeServer) -> None:
    """acquire_record_lock surfaces SharedStateUnavailableError if Valkey fails on owned()."""
    client = valkey_client_on(valkey_store)
    with acquire_record_lock(REPO, 42, client=client, process_lock=threading.Lock()) as guard:
        valkey_store.connected = False
        with pytest.raises(SharedStateUnavailableError) as raised:
            guard.check_owned()
        assert raised.value.exit_code == 75
