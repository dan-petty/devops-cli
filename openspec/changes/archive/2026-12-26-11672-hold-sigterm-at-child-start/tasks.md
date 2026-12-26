# Tasks

## 1. The hold of SIGTERM (code)

- [x] 1.1 Send SIGTERM after the exec and before the record in a fresh interpreter, for both handlers, and see the child stay
  - Verification: `$ uv run pytest -q -n 0 tests/core/test_process_contract.py -k while_a_child_starts`
- [x] 1.2 Hold both signals in `_run_child`, `spawn_sandbox` and `spawn_attached`, and send each held signal again when the start or a handler raises
  - Verification: `$ uv run pytest -q -n 0 tests/core/test_signal_hold.py tests/core/test_process.py`
