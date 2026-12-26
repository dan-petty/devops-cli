# Tasks

## 1. A signal of a test ends the wait of the main thread

Kind: Python tests. Changes: `tests/support/main_thread_signals.py`, `tests/core/test_main_thread_signals.py`, `tests/core/test_process.py`.

- [x] 1.1 Write a test for a signal that sets its flag and ends no system call. It fails without the wake
  - Verification: `$ uv run pytest -n 0 tests/core/test_main_thread_signals.py`
- [x] 1.2 Use the helper in each test that sends a signal to the main thread from another thread
  - Verification: `$ grep -c pthread_kill tests/core/test_process.py` (prints 0)
  - Verification: `$ uv run pytest -n 4 tests/core/test_process.py`
