# Tasks

## 1. `flush` returns whether it ended by its deadline

Kind: behavior.

- [x] 1.1 Add failing tests to `tests/telemetry/test_flush_deadline.py`: a held flush lock, a provider that hangs, a pending export and a closed client give `False`; a flush that ends gives `True`, also for a refused export.
  Verification: `$ uv run pytest -n 4 tests/telemetry/test_flush_deadline.py`
- [x] 1.2 Return the result from `flush` and `_flush_with_deadline` in `src/devops_cli/telemetry/tracer.py`.
  Verification: `$ uv run pytest -n 4 tests/telemetry/test_flush_deadline.py && uv run mypy src/devops_cli/telemetry/tracer.py`

## 2. `telemetry test` reports the export result

Kind: behavior.

- [x] 2.1 Add failing tests to `tests/commands/test_telemetry_cmd.py`: a refused connection, an HTTP error, a flush at its deadline, telemetry that is off and a sampler that drops the span each exit 1 with their message and no success line; an accepted export exits 0; a failure from before the command does not count.
  Verification: `$ uv run pytest -n 4 tests/commands/test_telemetry_cmd.py`
- [x] 2.2 Flush, and read the export failures, the flush result and the sampled flag in `telemetry_test_cmd`. Add `DEFAULT_TELEMETRY_TEST_FLUSH_SECONDS`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_telemetry_cmd.py tests/commands/test_telemetry_monitoring_dry_run.py`
- [x] 2.3 Regenerate the documents and the snapshot of the MCP tool listing from the new help.
  Verification: `$ uv run devops docs check && uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_listing.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
