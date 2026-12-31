# Tasks

## 1. Add search failure diagnostics to the visibility tests

Kind: other. This group edits tests only and adds no test of a helper that only tests use.

- [ ] 1.1 In `tests/commands/test_brain_endpoint_visibility.py`, add an autouse fixture that calls `caplog.set_level(logging.DEBUG, logger="devops_cli.roadmap")`, and import `logging`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py`
- [ ] 1.2 In `_search` of `tests/commands/test_brain_endpoint_visibility.py`, read the JSON answer once and assert that `unavailable` is empty and `tier` is not `unavailable`, with an `AssertionError` message that names both values, then keep the existing filter and sort.
  Verification: `$ uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py`
- [ ] 1.3 Confirm the fault report manually: temporarily make `brain_durable.search_entries` raise `BrainStoreError` with a unique message, run `test_a_private_session_reads_its_repository_and_the_owner_scope`, check that the report names `entries` and the message, then remove the temporary edit.
  Verification: `$ uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py` on `main` and post one comment on #12323 that all tests in the module pass.
