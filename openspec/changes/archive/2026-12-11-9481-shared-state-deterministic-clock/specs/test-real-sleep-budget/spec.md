# Delta for test-real-sleep-budget

## ADDED Requirements

### Requirement: Thread polling under ClockFake does not advance simulated time
`wait_until` and `wait_while_running` in `tests/support/waits.py` SHALL yield using `threading.Event().wait(POLL_INTERVAL_SECONDS)` inside `poll_sleep()` so polling another thread or process does not advance `ClockFake` / `time-machine` or charge the real-sleep budget.

#### Scenario: wait_until under ClockFake preserves simulated time
- **WHEN** `tests/server/test_service_shared_state.py::test_wait_until_does_not_shift_fake_clock_while_polling` runs `wait_until` for 5 polls with the `clock` fixture installed
- **THEN** `datetime.now(UTC).timestamp()` stays unchanged and `clock.waits` stays empty
