"""The runs that a model phase makes at the same time, each in a thread of its own (#11390).

A phase with more than one run waits for them up to a limit and goes on with the runs that ended.
Nothing can stop a run that is late: it can wait for the answer of a model. So its thread is a
daemon, the main thread writes each file of the phase, and `end_with_late_runs` ends the process.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, wait
from dataclasses import dataclass

from devops_cli.ai.pydantic_ai_bridge import managed_thread_event_loop
from devops_cli.roadmap.job_result import AttemptContext, attempt_context
from devops_cli.telemetry.tracer import bind_context

# The wait of `end_with_late_runs`: the command exports its telemetry in this time.
_EXIT_SECONDS = 30.0


@dataclass(frozen=True)
class RunEnd[T]:
    """How a run ended: its `result`, or its `error`, or none of them for a run that is late.
    `tally` is `paused`, and that of a late run holds the calls that ended before the limit."""

    result: T | None
    error: BaseException | None
    tally: AttemptContext

    @property
    def late(self) -> bool:
        return self.result is None and self.error is None


def runs_at_once[T](
    work: Callable[[AttemptContext], T], *, count: int, seconds: float
) -> list[RunEnd[T]]:
    """Run `work` `count` times at the same time and wait `seconds` for all of them.

    Each run has a copy of the context of the caller, which holds the repository, the labels and
    the open spans, and an event loop of its own. So `work` makes the clients that it uses: a
    client belongs to one event loop. `work` gets the tally of its run, which is open."""
    tallies = [AttemptContext(start_time=time.perf_counter()) for _ in range(count)]

    def run(index: int) -> T:
        with managed_thread_event_loop(), attempt_context() as tally:
            tallies[index] = tally
            return work(tally)

    futures = [_started(bind_context(run, index), index + 1) for index in range(count)]
    ended = wait(futures, timeout=seconds).done
    return [
        _end(future if future in ended else None, tally.joined().paused())
        for future, tally in zip(futures, tallies, strict=True)
    ]


def _end[T](future: Future[T] | None, tally: AttemptContext) -> RunEnd[T]:
    if future is None:
        return RunEnd(None, None, tally)
    error = future.exception()
    return RunEnd(None if error is not None else future.result(), error, tally)


def _started[T](work: Callable[[], T], number: int) -> Future[T]:
    """Start `work` in a daemon thread. A pool of `concurrent.futures` joins its threads at the
    exit of the process, so a late run would hold it."""
    future: Future[T] = Future()

    def run() -> None:
        try:
            future.set_result(work())
        except BaseException as exc:  # noqa: BLE001 -- the caller gets each error of the run
            future.set_exception(exc)

    threading.Thread(target=run, name=f"phase-run-{number}", daemon=True).start()
    return future


def end_with_late_runs() -> None:
    """End this process with the exit code 0 after `_EXIT_SECONDS`, when it did not end before. A
    phase calls it when its outputs are written and a run is late: a library can give the call of
    that run to a thread that Python joins at the exit."""
    timer = threading.Timer(_EXIT_SECONDS, os._exit, args=(0,))
    timer.daemon = True
    timer.start()


__all__ = ["RunEnd", "end_with_late_runs", "runs_at_once"]
