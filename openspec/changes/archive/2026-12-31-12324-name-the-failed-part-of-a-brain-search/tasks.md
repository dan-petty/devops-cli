# Tasks

## 1. Name the failed part

Kind: other. This group changes a test helper and adds no test.

- [x] 1.1 In `tests/commands/test_brain_endpoint_visibility.py`, check the tier and the failed parts of the answer in `_search`, and add the fixture `brain_log`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py`
- [x] 1.2 With a store read that raises `BrainStoreError`, and with an endpoint that gives no answer, read the report of the failed test. It names the part `entries` or the missing answer, and the debug line with the cause.
  Verification: a trial with two temporary tests that is not part of the change
