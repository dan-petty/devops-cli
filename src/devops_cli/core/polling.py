"""One poll helper and two delay stops on tenacity, all reading the clock seam (#8503).

Tenacity's own `stop_after_delay` and `stop_before_delay` read `time.monotonic`, which the clock
seam does not reach, so a test with the `clock` fixture would wait in real time. The stops here
read `clock.monotonic` at each check, and `poll` waits through `clock.sleep`. Read both through the
module (`from devops_cli.core import clock`), because the `clock` fixture replaces the module
attributes and a from-import keeps the real function.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, cast

from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_not_result,
    stop_after_attempt,
    wait_fixed,
)
from tenacity.stop import stop_any, stop_base

from devops_cli.core import clock
from devops_cli.exceptions import ValidationError

if TYPE_CHECKING:
    from concurrent.futures import Future


class StopBeforeDelay(stop_base):
    """Stop when the time since `started` plus the next wait is `budget` seconds or more.

    With no `started`, the time of construction counts as the start.
    """

    def __init__(self, budget: float, *, started: float | None = None) -> None:
        self._budget = budget
        self._started = clock.monotonic() if started is None else started

    def __call__(self, retry_state: RetryCallState) -> bool:
        elapsed = clock.monotonic() - self._started
        return elapsed + retry_state.upcoming_sleep >= self._budget


class StopAfterDelay(stop_base):
    """Stop when `budget` seconds have passed since `started`, checked after a read.

    With no `started`, the time of construction counts as the start.
    """

    def __init__(self, budget: float, *, started: float | None = None) -> None:
        self._budget = budget
        self._started = clock.monotonic() if started is None else started

    def __call__(self, retry_state: RetryCallState) -> bool:
        return clock.monotonic() - self._started >= self._budget


def poll[T](
    read: Callable[[], T],
    done: Callable[[T], bool],
    *,
    interval: float,
    timeout: float | None = None,
    attempts: int | None = None,
    on_timeout: Callable[[T], T],
) -> T:
    """Read until `done(result)` is true, waiting `interval` seconds between reads.

    The poll ends at the first of its bounds: `timeout` seconds since the call, checked after a
    read, or `attempts` reads. At the end, `on_timeout` gets the last read and gives the result of
    the poll or raises. An error from `read` leaves the poll at once.
    """
    if timeout is None and attempts is None:
        raise ValidationError("A poll needs a timeout or a number of attempts.")
    bounds: list[stop_base] = []
    if timeout is not None:
        bounds.append(StopAfterDelay(timeout))
    if attempts is not None:
        bounds.append(stop_after_attempt(attempts))

    def at_the_end(state: RetryCallState) -> T:
        # Tenacity calls it only after a read, so the state holds an outcome.
        return on_timeout(cast("Future[T]", state.outcome).result())

    return Retrying(
        stop=stop_any(*bounds),
        wait=wait_fixed(interval),
        retry=retry_if_not_result(done),
        retry_error_callback=at_the_end,
        sleep=clock.sleep,
    )(read)


__all__ = ["StopAfterDelay", "StopBeforeDelay", "poll"]
