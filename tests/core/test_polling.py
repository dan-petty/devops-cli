"""Tests of the poll helper and the delay stops of `devops_cli.core.polling` (#8503).

Each wait and each reading of the elapsed time goes through the clock seam, so the `clock`
fixture moves them and no test sleeps.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from tenacity import Retrying, retry_if_result, wait_fixed

from devops_cli.core import clock as clock_seam
from devops_cli.core.polling import StopAfterDelay, StopBeforeDelay, poll
from devops_cli.exceptions import ValidationError
from tests.support.fakes.clock import ClockFake


class _TimedOut(Exception):
    """What `on_timeout` raises in the tests that need an error at the end of a poll."""


class _Reads:
    """A read that gives the next of `values`, then the last one again, and counts its calls."""

    def __init__(self, *values: Any) -> None:
        self._values: Iterator[Any] = iter(values)
        self._last: Any = None
        self.count = 0

    def __call__(self) -> Any:
        self.count += 1
        self._last = next(self._values, self._last)
        return self._last


def _never(value: Any) -> bool:
    return False


def _truthy(value: Any) -> bool:
    return bool(value)


def _last_read(value: Any) -> Any:
    return value


def test_a_read_that_is_done_at_once_waits_for_nothing(clock: ClockFake) -> None:
    """The first read gives the result, with no wait and no second read."""
    read = _Reads("ready")

    result = poll(read, _truthy, interval=2.0, timeout=10.0, on_timeout=_last_read)

    assert (result, read.count, clock.waits) == ("ready", 1, [])


def test_a_poll_waits_the_interval_between_reads_until_the_read_is_done(clock: ClockFake) -> None:
    """Each read that is not done is followed by one wait of the interval."""
    read = _Reads("", "", "ready")

    result = poll(read, _truthy, interval=2.0, timeout=60.0, on_timeout=_last_read)

    assert (result, read.count, clock.waits) == ("ready", 3, [2.0, 2.0])


def test_a_poll_with_a_timeout_checks_the_deadline_after_a_read(clock: ClockFake) -> None:
    """The deadline stops the poll after the read that finds it passed, so a poll never reads less
    often than its deadline allows."""
    read = _Reads(*range(0, 100))

    result = poll(read, _never, interval=2.0, timeout=10.0, on_timeout=_last_read)

    assert (result, read.count, clock.waits) == (5, 6, [2.0] * 5)


def test_a_timeout_of_zero_reads_once_and_waits_for_nothing(clock: ClockFake) -> None:
    """A deadline that has passed at the first read ends the poll after that read."""
    read = _Reads("a", "b")

    result = poll(read, _never, interval=2.0, timeout=0.0, on_timeout=_last_read)

    assert (result, read.count, clock.waits) == ("a", 1, [])


def test_a_poll_with_attempts_reads_that_many_times(clock: ClockFake) -> None:
    """With only `attempts`, the poll makes that many reads and waits between them."""
    read = _Reads(*range(0, 100))

    result = poll(read, _never, interval=3.0, attempts=4, on_timeout=_last_read)

    assert (result, read.count, clock.waits) == (3, 4, [3.0] * 3)


def test_the_first_bound_to_pass_ends_a_poll_with_both(clock: ClockFake) -> None:
    """The attempts end the poll before the timeout, and the timeout ends it before the attempts."""
    by_attempts = _Reads(*range(0, 100))
    by_timeout = _Reads(*range(0, 100))

    first = poll(by_attempts, _never, interval=1.0, timeout=60.0, attempts=3, on_timeout=_last_read)
    clock.waits.clear()
    second = poll(by_timeout, _never, interval=1.0, timeout=2.0, attempts=50, on_timeout=_last_read)

    assert (first, by_attempts.count, second, by_timeout.count, clock.waits) == (
        2,
        3,
        2,
        3,
        [1.0, 1.0],
    )


def test_on_timeout_gets_the_last_read_and_gives_the_result(clock: ClockFake) -> None:
    """At the end of the poll, `on_timeout` gets the last read, and its value is the result."""
    seen: list[Any] = []

    def at_the_end(last: Any) -> str:
        seen.append(last)
        return f"gave up after {last}"

    result = poll(_Reads(1, 2, 3), _never, interval=1.0, attempts=3, on_timeout=at_the_end)

    assert (result, seen) == ("gave up after 3", [3])


def test_on_timeout_can_raise_the_error_of_the_poll(clock: ClockFake) -> None:
    """An error from `on_timeout` leaves the poll as it is."""

    def at_the_end(last: Any) -> Any:
        raise _TimedOut(last)

    with pytest.raises(_TimedOut, match="2"):
        poll(_Reads(1, 2), _never, interval=1.0, attempts=2, on_timeout=at_the_end)


def test_an_error_from_the_read_ends_the_poll_at_once(clock: ClockFake) -> None:
    """The error leaves the poll with no wait, no second read and no call of `on_timeout`."""
    calls: list[int] = []

    def read() -> str:
        calls.append(1)
        raise ValueError("unreadable")

    def at_the_end(last: Any) -> Any:
        raise AssertionError("on_timeout must not run")

    with pytest.raises(ValueError, match="unreadable"):
        poll(read, _truthy, interval=1.0, timeout=30.0, on_timeout=at_the_end)

    assert (len(calls), clock.waits) == (1, [])


def test_a_poll_without_a_bound_is_refused(clock: ClockFake) -> None:
    """A poll with no timeout and no attempts would never end."""
    with pytest.raises(ValidationError, match="timeout"):
        poll(_Reads(1), _never, interval=1.0, on_timeout=_last_read)


def test_a_poll_reads_the_clock_seam_when_it_starts(clock: ClockFake) -> None:
    """The time since the call of `poll` counts, not the time since the clock started."""
    clock.shift(1000.0)

    result = poll(_Reads(*range(0, 100)), _never, interval=5.0, timeout=10.0, on_timeout=_last_read)

    assert (result, clock.waits) == (2, [5.0, 5.0])


def _loop(stop: Callable[..., bool], interval: float) -> Callable[[Callable[[], bool]], Any]:
    """A loop that always retries, so only `stop` ends it."""
    return Retrying(
        stop=stop,
        wait=wait_fixed(interval),
        retry=retry_if_result(_truthy),
        retry_error_callback=lambda state: "stopped",
        sleep=clock_seam.sleep,
    )


def test_stop_before_delay_stops_when_the_next_wait_passes_the_budget(clock: ClockFake) -> None:
    """The loop stops at the read after which the next wait would reach the budget."""
    calls: list[int] = []

    def read() -> bool:
        calls.append(1)
        return True

    result = _loop(StopBeforeDelay(10.0), 4.0)(read)

    assert (result, len(calls), clock.waits) == ("stopped", 3, [4.0, 4.0])


def test_stop_before_delay_counts_from_the_start_it_is_given(clock: ClockFake) -> None:
    """With `started`, the time before the loop counts against the budget."""
    started = clock_seam.monotonic()
    clock.shift(7.0)

    result = _loop(StopBeforeDelay(10.0, started=started), 1.0)(lambda: True)

    assert (result, clock.waits) == ("stopped", [1.0, 1.0])


def test_stop_after_delay_stops_at_the_first_read_past_the_deadline(clock: ClockFake) -> None:
    """The next wait does not count: the loop stops at the read where the budget has passed."""
    calls: list[int] = []

    def read() -> bool:
        calls.append(1)
        return True

    result = _loop(StopAfterDelay(10.0), 4.0)(read)

    assert (result, len(calls), clock.waits) == ("stopped", 4, [4.0, 4.0, 4.0])


def test_stop_after_delay_counts_from_the_start_it_is_given(clock: ClockFake) -> None:
    """With `started`, a read that comes late stops the loop at once."""
    started = clock_seam.monotonic()
    clock.shift(30.0)

    result = _loop(StopAfterDelay(10.0, started=started), 1.0)(lambda: True)

    assert (result, clock.waits) == ("stopped", [])
