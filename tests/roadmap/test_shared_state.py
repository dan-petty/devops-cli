"""The keys that each pod of one installation shares in `valkey-roadmap` (#4563).

Two `ValkeyClient`s on one in-memory server stand for two pods. The request windows, the GraphQL
hold, the halt and the sentinel are coordination keys: a pod sees what the other pod wrote, and a
store that does not answer, or that lost its sentinel, fails closed with exit status 75. The
delivery marks are cache keys: a store that does not answer falls back to the local cache of the
process. The `clock` fixture moves the clock of the caller, of `limits` and of the fake's TTLs.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fakeredis import FakeServer

from devops_cli.exceptions import ServiceStoppingError, SharedStateUnavailableError
from devops_cli.roadmap.shared_state import (
    SENTINEL_KEY,
    DeliveryMarks,
    RequestLimits,
    RequestWindows,
    SharedState,
)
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


@pytest.mark.usefixtures("clock")
def test_two_pods_together_send_at_most_the_hourly_limit(server: FakeServer) -> None:
    first, second = _windows(server), _windows(server)
    first.admit()
    second.admit()
    first.admit()
    second.close()

    with pytest.raises(ServiceStoppingError, match="does not wait for the shared request windows"):
        second.admit()
    assert (first.spent(), second.spent()) == (3, 3)


def test_a_request_that_makes_content_waits_for_the_minute_window_of_the_other_pod(
    server: FakeServer, clock: ClockFake
) -> None:
    first, second = _windows(server), _windows(server, clock)
    first.admit(content=True)
    first.admit(content=True)

    second.admit(content=True)

    assert (sum(clock.waits) > 60, max(clock.waits), second.spent(content=True)) == (True, 1.0, 3)


@pytest.mark.usefixtures("clock")
def test_a_request_that_makes_no_content_passes_a_full_content_window(server: FakeServer) -> None:
    first, second = _windows(server), _windows(server)
    first.admit(content=True)
    first.admit(content=True)
    second.close()

    second.admit()

    assert (second.spent(), second.spent(content=True)) == (3, 2)


@pytest.mark.usefixtures("clock")
def test_a_cut_refuses_a_request_that_the_windows_have_room_for(server: FakeServer) -> None:
    windows = _windows(server)
    windows.cut()

    with pytest.raises(ServiceStoppingError, match="drain wait is over"):
        windows.admit()
    assert windows.spent() == 0


def test_the_windows_send_their_commands_on_the_pool_of_the_client(server: FakeServer) -> None:
    sent: list[str] = []
    client = valkey_client_on(server, after_command=lambda words: sent.append(str(words[0])))
    windows = RequestWindows(client, _INSTALLATION, _LIMITS)

    windows.admit()

    assert {"EVALSHA"} <= set(sent)
    assert client.keys("roadmap:v1:limits:*") == [
        f"roadmap:v1:limits:LIMITER/{_INSTALLATION}/all/3/1/hour"
    ]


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
