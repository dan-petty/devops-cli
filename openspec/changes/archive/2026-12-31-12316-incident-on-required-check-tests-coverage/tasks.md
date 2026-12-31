# Tasks

## 1. Raise the fake endpoint server budget

Kind: other. This group changes a test fixture only and adds no test.

- [x] 1.1 In `tests/support/fakes/brain_endpoint.py`, add `_SERVER_BUDGET_SECONDS: Final = 30.0` beside `_CLIENT_TIMEOUT_SECONDS` and set `DEVOPS_CLI_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS` to it with `monkeypatch.setenv` in the `brain_endpoint` fixture.
  Verification: `$ uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py`
- [x] 1.2 Run the other brain endpoint test modules that use the shared fixture to confirm the longer budget does not alter their outcomes.
  Verification: `$ uv run pytest -n 4 tests/commands/test_brain_endpoint_writes.py tests/commands/test_brain_endpoint_commands.py tests/ai/mcp/test_brain_endpoint_outcomes.py`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/commands/test_brain_endpoint_visibility.py` on the merged `main` and post one comment on #12316 that all tests in the module pass.
