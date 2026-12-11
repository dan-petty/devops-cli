# Tasks: #9481

## 1. Regression Test and Fix
- [x] 1.1 Add failing regression test `test_wait_until_does_not_shift_fake_clock_while_polling` in `tests/server/test_service_shared_state.py`.
- [x] 1.2 Replace `clock.sleep(POLL_INTERVAL_SECONDS)` with `threading.Event().wait(POLL_INTERVAL_SECONDS)` inside `with poll_sleep():` in `tests/support/waits.py`.
- [x] 1.3 Run `tests/server/test_service_shared_state.py`, `tests/server/test_service_rows_lease.py`, `tests/server/test_server_start_seam.py`, and `tests/invariants/test_hermetic_floor.py`.
