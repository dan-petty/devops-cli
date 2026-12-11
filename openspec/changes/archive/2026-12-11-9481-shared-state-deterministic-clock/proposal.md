# Proposal: #9481

## Why
`tests/support/waits.py` called `clock.sleep(POLL_INTERVAL_SECONDS)` inside `wait_until` and `wait_while_running`. When a test also installs the `clock` (`ClockFake`) fixture, `clock.sleep` delegates to `ClockFake.sleep`, which returns immediately with zero CPU yield and advances `time-machine` by `0.01 s` per spin. In `tests/server/test_service_shared_state.py::test_graphql_hold_and_halt_share_across_services_and_update_gauges`, this tight spin shifted simulated wall time mid-`SharedState.clock_skew()`, causing intermittent CI shard failures on `assert abs(skew - 30.0) < 1.0`.

## What Changes
- Replace `clock.sleep(POLL_INTERVAL_SECONDS)` with `threading.Event().wait(POLL_INTERVAL_SECONDS)` inside `with poll_sleep():` in `wait_until` and `wait_while_running` (`tests/support/waits.py`), matching the real-wait pattern already used for `subprocess` in `tests/support/fakes/clock.py`.
- Add deterministic regression test `test_wait_until_does_not_shift_fake_clock_while_polling` in `tests/server/test_service_shared_state.py` proving `wait_until` under `ClockFake` leaves simulated wall time and `clock.waits` unchanged.

## Capabilities

### Modified Capabilities
- `test-real-sleep-budget`: Ensure `wait_until` and `wait_while_running` yield to other threads without advancing `ClockFake` / `time-machine` while remaining exempt from the real-sleep budget.

## Impact
- **CI Reliability**: Eliminates the intermittent `test_service_shared_state.py` clock-skew flake across CI shards and prevents busy-spinning under `ClockFake`.

## Feasibility
Confirmed via deterministic TDD failure before the change (`datetime.now(UTC).timestamp()` shifted by `+0.04 s` across 4 polls and recorded `clock.waits == [0.01, 0.01, 0.01, 0.01]`) and verified passing across `test_service_shared_state.py`, `test_service_rows_lease.py`, `test_server_start_seam.py`, and `test_hermetic_floor.py`.

## Existing Tool Considered
No new tool is needed; uses Python stdlib `threading.Event().wait`.
