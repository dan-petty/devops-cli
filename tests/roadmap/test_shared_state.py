"""The keys that each pod of one installation shares in `valkey-roadmap` (#4563).

Two `ValkeyClient`s on one in-memory server stand for two pods. The request windows, the GraphQL
hold, the halt and the sentinel are coordination keys: a pod sees what the other pod wrote, and a
store that does not answer, or that lost its sentinel, fails closed with exit status 75. The
delivery marks are cache keys: a store that does not answer falls back to the local cache of the
process. The `clock` fixture moves the clock of the caller, of `limits` and of the fake's TTLs.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fakeredis import FakeServer

from devops_cli.config.constants import (
    CONST_SERVICE_METRIC_BUDGET_HOLDS,
    CONST_SERVICE_METRIC_BUDGET_SPENT,
)
from devops_cli.exceptions import ServiceStoppingError, SharedStateUnavailableError
from devops_cli.github.request_scope import request_scope
from devops_cli.roadmap.shared_state import (
    SENTINEL_KEY,
    WINDOW_KEY_PREFIX,
    DeliveryMarks,
    RequestLimits,
    RequestWindows,
    SharedState,
)
from devops_cli.roadmap.sweep import should_skip_near_cap
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.valkey.cache import ValkeyCacheTier
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.valkey import valkey_client_on

_INSTALLATION = "4563"
_LIMITS = RequestLimits(per_hour=3, content_per_minute=2, content_per_hour=4)


def _state(server: FakeServer, clock: Callable[[], float] = time.time) -> SharedState:
    return SharedState(valkey_client_on(server), _INSTALLATION, clock=clock)


def _windows(server: FakeServer, clock: ClockFake | None = None) -> RequestWindows:
    sleep = None if clock is None else clock.sleep
    return RequestWindows(valkey_client_on(server), _INSTALLATION, _LIMITS, sleep=sleep)


@pytest.fixture
def server() -> FakeServer:
    """An in-memory store that holds the sentinel, as a store that kept its data does."""
    store = FakeServer(server_type="valkey")
    assert _state(store).write_sentinel()
    return store


def test_a_hold_of_one_pod_stops_the_rounds_of_the_other_until_its_reset(
    server: FakeServer, clock: ClockFake
) -> None:
    first, second = _state(server), _state(server)
    reset = datetime.fromtimestamp(int(datetime.now(UTC).timestamp()) + 120, UTC)

    held = first.hold_graphql(reset)
    earlier = second.hold_graphql(reset - timedelta(seconds=60))
    before = (second.round_hold(), second.graphql_hold())
    clock.shift(121)

    assert (held, earlier, before, second.round_hold()) == (True, False, ("graphql", reset), None)


def test_a_later_reset_moves_the_hold(server: FakeServer, clock: ClockFake) -> None:
    state = _state(server)
    now = int(datetime.now(UTC).timestamp())
    first = datetime.fromtimestamp(now + 60, UTC)
    later = datetime.fromtimestamp(now + 300, UTC)

    assert (state.hold_graphql(first), state.hold_graphql(later), state.graphql_hold()) == (
        True,
        True,
        later,
    )
    clock.shift(61)
    assert state.round_hold() == "graphql"


def test_a_halt_stays_after_a_restart_until_it_is_cleared(server: FakeServer) -> None:
    first = _state(server)
    assert first.halt('{"repo": "example/repository"}')
    assert not first.halt('{"repo": "example/other"}')

    restarted = _state(server)

    assert (restarted.round_hold(), restarted.halt_record()) == (
        "halt",
        '{"repo": "example/repository"}',
    )
    assert (restarted.clear_halt(), restarted.clear_halt(), restarted.round_hold()) == (
        True,
        False,
        None,
    )


def test_a_store_with_no_sentinel_fails_each_round_closed() -> None:
    store = FakeServer(server_type="valkey")
    state = _state(store)

    with pytest.raises(SharedStateUnavailableError) as raised:
        state.round_hold()
    assert (raised.value.exit_code, raised.value.error_code, raised.value.details) == (
        75,
        "SHARED_STATE_UNAVAILABLE",
        {"key": SENTINEL_KEY},
    )
    with pytest.raises(SharedStateUnavailableError, match="holds no roadmap:v1:sentinel"):
        state.require_sentinel()
    assert (state.write_sentinel(), state.write_sentinel(), state.round_hold()) == (
        True,
        False,
        None,
    )


@pytest.mark.usefixtures("clock")
def test_a_store_that_does_not_answer_fails_the_coordination_keys_closed(
    server: FakeServer,
) -> None:
    state, windows = _state(server), _windows(server)
    server.connected = False

    failures = []
    for call in (state.round_hold, windows.admit, state.clock_skew, state.clear_halt):
        with pytest.raises(SharedStateUnavailableError) as raised:
            call()
        failures.append(raised.value.exit_code)

    assert failures == [75, 75, 75, 75]


@pytest.mark.usefixtures("clock")
def test_the_clock_skew_is_the_caller_clock_less_the_store_clock(server: FakeServer) -> None:
    now = datetime.now(UTC).timestamp()
    state = _state(server, clock=lambda: now + 30)

    assert round(state.clock_skew(), 3) == 30.0


def test_a_delivery_that_one_router_accepted_is_a_repeat_in_the_other(server: FakeServer) -> None:
    first = DeliveryMarks(ValkeyCacheTier(valkey_client_on(server)))
    second_client = valkey_client_on(server)
    second = DeliveryMarks(ValkeyCacheTier(second_client))

    first.mark_seen("2f1a-delivery", "roadmap")

    assert (
        second.is_seen("2f1a-delivery", "roadmap"),
        second.is_seen("2f1a-delivery", "renovate"),
        second.is_seen("other-delivery", "roadmap"),
        second_client.execute("TTL", DeliveryMarks.key("2f1a-delivery", "roadmap")),
    ) == (True, False, False, 86400)


def test_a_delivery_mark_falls_back_to_the_process_when_the_store_does_not_answer(
    server: FakeServer,
) -> None:
    first = DeliveryMarks(ValkeyCacheTier(valkey_client_on(server)))
    second = DeliveryMarks(ValkeyCacheTier(valkey_client_on(server)))
    server.connected = False

    first.mark_seen("2f1a-delivery", "roadmap")

    assert (
        first.is_seen("2f1a-delivery", "roadmap"),
        second.is_seen("2f1a-delivery", "roadmap"),
    ) == (
        True,
        False,
    )


@pytest.mark.parametrize(
    ("limits", "content", "window"),
    [
        (RequestLimits(3, 2, 4), False, "core/hour"),
        (RequestLimits(3, 2, 4), True, "content/minute"),
        (RequestLimits(100, 2, 2), True, "content/hour"),
    ],
    ids=["core", "content", "two-full-windows"],
)
def test_a_long_wait_writes_one_line_that_names_the_full_window(
    limits: RequestLimits,
    content: bool,
    window: str,
    server: FakeServer,
    clock: ClockFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A sweep that waited for a full window ended at its deadline, and its log named no cause. The
    line comes once for a wait, after 10 seconds. When two windows are full, it names the one that
    has room last (#11266)."""
    windows = RequestWindows(valkey_client_on(server), _INSTALLATION, limits, sleep=clock.sleep)
    for _ in range(limits.content_per_minute if content else limits.per_hour):
        windows.admit(content=content)
    clock.after_each_sleep(lambda: clock.shift(3600) if len(clock.waits) == 20 else None)

    with request_scope(row="redeliver"), caplog.at_level(logging.WARNING):
        windows.admit(content=content)

    lines = [record.getMessage() for record in caplog.records if "is full" in record.getMessage()]
    assert (len(clock.waits), len(lines)) == (20, 1)
    assert all(part in lines[0] for part in (window, "redeliver", _INSTALLATION, "10 s"))


def test_a_short_wait_writes_no_line(
    server: FakeServer, clock: ClockFake, caplog: pytest.LogCaptureFixture
) -> None:
    """Near a full window most requests wait for a second or two. Such a wait is no finding, and a
    line for each would hide the long ones (#11266)."""
    windows = _windows(server, clock)
    for _ in range(_LIMITS.per_hour):
        windows.admit()
    clock.shift(3595)

    with caplog.at_level(logging.WARNING):
        windows.admit()

    assert (0 < len(clock.waits) < 10, caplog.records) == (True, [])


@pytest.mark.parametrize(
    ("reads", "writes", "free"), [(0, 0, 1.0), (2, 0, 1 / 3), (0, 2, 1 / 3), (0, 1, 2 / 3)]
)
def test_the_free_part_is_the_one_of_the_fuller_hourly_window(
    reads: int, writes: int, free: float, server: FakeServer
) -> None:
    """The free part is the smaller one of the two hourly windows (#11266)."""
    windows = _windows(server)
    for _ in range(reads):
        windows.admit()
    for _ in range(writes):
        windows.admit(content=True)

    assert windows.remaining_ratio() == pytest.approx(free)


_RESOURCE_PAIRS = [
    ("graphql", "core"),
    ("search", "core"),
    ("core", "graphql"),
    ("core", "search"),
    ("search", "graphql"),
]


@pytest.mark.parametrize(("full", "other"), _RESOURCE_PAIRS)
def test_a_full_window_of_one_resource_holds_no_request_of_another(
    full: str, other: str, server: FakeServer
) -> None:
    """GitHub has one limit for each resource, but GraphQL and search requests took places that a
    REST request then waited for (#11446)."""
    windows, pod = _windows(server), _windows(server)
    for _ in range(_LIMITS.per_hour):
        windows.admit(resource=full)
    pod.close()

    pod.admit(resource=other)

    with pytest.raises(ServiceStoppingError, match="does not wait"):
        pod.admit(resource=full)


def test_the_budget_reads_only_the_requests_of_core(server: FakeServer) -> None:
    """The spent requests, the free part and the gauge of the budget are the ones of `core`, which
    the budget alert compares with the limit (#11446)."""
    windows = _windows(server)
    windows.admit()
    windows.close()
    for resource in ("search", "graphql", "graphql"):
        windows.admit(resource=resource)

    assert (
        windows.spent(),
        windows.remaining_ratio(),
        GLOBAL_METRICS.get_gauge_value(CONST_SERVICE_METRIC_BUDGET_SPENT),
    ) == (1, pytest.approx(2 / 3), 1.0)


def test_a_hold_counts_one_time_when_another_resource_passes(server: FakeServer) -> None:
    """A GraphQL request and a search pass while a `core` request waits. The wait stays one hold
    (#11446)."""
    passing = iter(("graphql", "search"))

    def sleep(_seconds: float) -> None:
        resource = next(passing, None)
        if resource is None:
            windows.close()
        else:
            windows.admit(resource=resource)

    windows = RequestWindows(valkey_client_on(server), _INSTALLATION, _LIMITS, sleep=sleep)
    for _ in range(_LIMITS.per_hour):
        windows.admit()
    before = GLOBAL_METRICS.get_counter(CONST_SERVICE_METRIC_BUDGET_HOLDS)

    with pytest.raises(ServiceStoppingError, match="does not wait"):
        windows.admit()

    assert GLOBAL_METRICS.get_counter(CONST_SERVICE_METRIC_BUDGET_HOLDS) - before == 1


def test_a_graphql_write_counts_in_the_windows_of_the_requests_that_make_content(
    server: FakeServer,
) -> None:
    """The secondary limits of GitHub for content count each request, whatever its resource is
    (#11446)."""
    windows = _windows(server)
    for resource in ("core", "graphql"):
        windows.admit(content=True, resource=resource)
    windows.close()

    with pytest.raises(ServiceStoppingError, match="does not wait"):
        windows.admit(content=True, resource="graphql")

    assert (windows.spent(), windows.spent(content=True)) == (1, 2)


def test_a_full_write_window_leaves_no_free_part(server: FakeServer) -> None:
    """The window of all requests has room, and the hourly window of the requests that make content
    is full. The sweep then skips its low-priority rows (#11266)."""
    limits = RequestLimits(per_hour=100, content_per_minute=10, content_per_hour=2)
    windows = RequestWindows(valkey_client_on(server), _INSTALLATION, limits)
    for _ in range(2):
        windows.admit(content=True)

    ratio = windows.remaining_ratio()

    assert (ratio, should_skip_near_cap("redeliver", remaining_ratio=ratio)) == (0.0, True)


def test_clear_deletes_each_window_of_the_installation_and_no_other(server: FakeServer) -> None:
    """`clear` sends DEL of the exact key of each window of its installation and sends no KEYS, so
    the ACL user router, which may not run KEYS, removes the windows of a probe (#9468)."""
    sent: list[tuple[str, ...]] = []
    probe = RequestWindows(
        valkey_client_on(server, after_command=lambda args: sent.append(tuple(map(str, args)))),
        "check-probe",
        _LIMITS,
    )
    other = _windows(server)
    probe.admit(content=True)
    probe.admit(resource="graphql")
    other.admit(content=True)

    probe.clear()

    reader = valkey_client_on(server)
    left = sorted(str(key) for key in reader.execute("KEYS", f"{WINDOW_KEY_PREFIX}*"))
    assert (
        [key for key in left if "check-probe" in key],
        len(left),
        [args for args in sent if args[0].upper() == "KEYS"],
        probe.spent(content=True),
        other.spent(content=True),
    ) == ([], 3, [], 0, 1)


def test_shared_state_helpers_cover_limit_installation_resolution_and_install_paths(
    server: FakeServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    from devops_cli.github.rate_limiter import disable_quota_ledger, set_request_gate
    from devops_cli.roadmap.shared_state import (
        install_shared_windows,
        installation_id_from_settings,
    )

    windows = _windows(server)
    assert windows.limit == _LIMITS.per_hour
    explicit_client = valkey_client_on(server)

    fake_cfg = SimpleNamespace(
        service=SimpleNamespace(
            github_app=SimpleNamespace(
                installation_ids={"dan-petty": 999},
                installation_id_for=lambda _owner: None,
            )
        )
    )
    monkeypatch.setattr("devops_cli.config.settings.load_settings", lambda: fake_cfg)
    assert installation_id_from_settings("other/repo") == "999"
    fake_cfg.service.github_app.installation_ids = {}
    assert installation_id_from_settings(None) == "default"

    monkeypatch.setattr("devops_cli.roadmap.shared_state.roadmap_state_tier", lambda: None)
    with pytest.raises(SharedStateUnavailableError) as raised:
        install_shared_windows(optional=False)
    assert raised.value.exit_code == 75

    try:
        installed = install_shared_windows(
            installation="4563", limits=_LIMITS, client=explicit_client
        )
        assert installed is not None
        assert installed.limit == _LIMITS.per_hour
    finally:
        set_request_gate(None)
        disable_quota_ledger(disabled=False)
