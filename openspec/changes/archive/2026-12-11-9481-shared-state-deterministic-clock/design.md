# Design: #9481

## Context
`wait_until` polls for another thread or process to change state and measures its deadline against real `time.monotonic()`. Under `ClockFake`, `devops_cli.core.clock.sleep` is replaced by `ClockFake.sleep`, which shifts `time-machine` without sleeping.

## Goals / Non-Goals
- **Goals**: Yield the polling thread for `POLL_INTERVAL_SECONDS` without mutating `ClockFake` or charging the real-sleep budget.
- **Non-Goals**: Changing `ClockFake.sleep` behavior for code under test that intentionally advances simulated time.

## Decisions
- Use `threading.Event().wait(POLL_INTERVAL_SECONDS)` inside `with poll_sleep():` in both `wait_until` and `wait_while_running`, consistent with `tests/support/fakes/clock.py:115`.

## Risks / Trade-offs
- None; tests waiting on background threads now actually yield the GIL/CPU for 10 ms instead of starving the background thread while racing `time-machine`.
