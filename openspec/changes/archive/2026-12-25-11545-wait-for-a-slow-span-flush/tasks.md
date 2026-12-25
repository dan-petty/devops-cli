# Tasks

## 1. Wait for the exports before a read

Kind: other.

- [x] 1.1 Give the flush before a read the bound of the tests, and fail a read whose flush did not end
  - Verification: `$ uv run pytest -n 0 tests/telemetry/test_flush_deadline.py`
- [x] 1.2 Name the bound and the failed read in the testing guide
  - Verification: `$ uv run pytest -n 4 tests/docs`
