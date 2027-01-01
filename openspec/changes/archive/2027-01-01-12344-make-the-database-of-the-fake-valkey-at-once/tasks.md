# Tasks

## 1. Make the database before two threads connect

Kind: tests.

- [x] 1.1 In `valkey_client_on`, make database 0 of the server before the client.
  Verification: `$ uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py tests/valkey`
- [x] 1.2 Remove the call of `reset_entries_cache` from the fixture `seed`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py`
