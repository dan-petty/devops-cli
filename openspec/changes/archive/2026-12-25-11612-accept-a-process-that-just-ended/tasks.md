# Tasks

## 1. Test support

- [x] 1.1 Accept a watched child that is reaped just before its signal, still kill the grandchild, and close each pidfd. The test reaps the child before the signal, so it fails on the base in each run.
  - Verification: `$ uv run pytest -q -n 0 tests/core/test_process.py -k ends_just_before`
- [x] 1.2 Keep the other tests that use the watch.
  - Verification: `$ uv run pytest -q -n 4 tests/core/test_process.py tests/core/test_process_contract.py`
