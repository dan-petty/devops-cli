"""The seconds of one step of a roadmap job (#4066).

A job sends one sample of `devops_cli_roadmap_step_seconds` for each call of a step, under four
labels: `repo`, `row`, `step` and `result`. The stage row (#4066), the implement row (#4067) and
the intake row (#7595) share this scheme, so a dashboard groups by `row` and `step` and needs no
second metric. The `step`
value is the value of a `StepName` member. The `result` is `ok`, or `error` when an exception
leaves the step, or when the caller calls `fail()` on the handle for a step that ends with a
failure and raises nothing. The exception goes on as before: the timer swallows none.
"""

from __future__ import annotations

from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from devops_cli.core import clock
from devops_cli.telemetry.instruments import ROADMAP_STEP_SECONDS, emit

if TYPE_CHECKING:
    from collections.abc import Iterator

    from devops_cli.roadmap.failure import StepName

RESULT_OK: Final = "ok"
RESULT_ERROR: Final = "error"
IMPLEMENT_ROW: Final = "implement"
ROUND_ROW: Final = "round"

_KEEP: Final[object] = object()
_CURRENT_ROW: ContextVar[str] = ContextVar("roadmap_step_row", default=ROUND_ROW)
_CURRENT_LANE: ContextVar[str | None] = ContextVar("roadmap_step_lane", default=None)


def current_step_row() -> str:
    """The active row name for `devops_cli_roadmap_step_seconds` (`round` outside any row, #9199)."""
    return _CURRENT_ROW.get()


def current_step_lane() -> str | None:
    """The active lane name for `devops_cli_roadmap_step_seconds`, or None outside a lane (#9199)."""
    return _CURRENT_LANE.get()


@contextmanager
def step_scope(*, row: Any = _KEEP, lane: Any = _KEEP) -> Iterator[None]:
    """Bind the active row and/or lane for nested step timers such as `listing` (#9199)."""
    row_reset = _CURRENT_ROW.set(row) if row is not _KEEP else None
    lane_reset = _CURRENT_LANE.set(lane) if lane is not _KEEP else None
    try:
        yield
    finally:
        if lane_reset is not None:
            _CURRENT_LANE.reset(lane_reset)
        if row_reset is not None:
            _CURRENT_ROW.reset(row_reset)


@dataclass
class StepTimer:
    """The handle of a timed step. A caller that ends a step with a failure and no exception calls
    `fail()`, and the sample gets the result `error`."""

    result: str = RESULT_OK

    def fail(self) -> None:
        self.result = RESULT_ERROR


@contextmanager
def observe_step(
    repo: str | None,
    row: str,
    step: StepName,
    *,
    lane: str | None = None,
) -> Iterator[StepTimer]:
    """Time the block on the monotonic clock and send the seconds under `repo`, `row`, `step`,
    `result`, and optional `lane` (#9199). A caller with no repository, such as the replay of the
    golden set, sends nothing, so a replay adds no `repo` value to the series."""
    started = clock.monotonic()
    timer = StepTimer()
    try:
        yield timer
    except BaseException:
        timer.fail()
        raise
    finally:
        if repo:
            labels = {"repo": repo, "row": row, "step": step.value, "result": timer.result}
            if lane is not None:
                labels["lane"] = lane
            emit(ROADMAP_STEP_SECONDS, clock.monotonic() - started, labels)


def observe_implement(repo: str | None, step: StepName) -> AbstractContextManager[StepTimer]:
    """`observe_step` for the implement row (#4067): the step `publish`."""
    return observe_step(repo, IMPLEMENT_ROW, step)


__all__ = [
    "IMPLEMENT_ROW",
    "RESULT_ERROR",
    "RESULT_OK",
    "ROUND_ROW",
    "StepTimer",
    "current_step_lane",
    "current_step_row",
    "observe_implement",
    "observe_step",
    "step_scope",
]
