# Tasks

## 1. The option (behavior)

- [x] 1.1 Write failing CLI tests in `tests/commands/test_telemetry_cmd.py` covering `--help`, `--source loki --loki-url ... --dry-run`, `--source loki --loki-url ...` with `loki.url` empty, and `--loki-url` overriding `loki.url`.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_telemetry_cmd.py -q`
- [x] 1.2 Add `--loki-url` and `HELP.telemetry.usage_errors_loki_url`, pass `loki_url` to `plan_telemetry_usage_errors` and `build_usage_error_report`, regenerate docs with `uv run devops docs generate`, and update the MCP tool listing snapshot.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_telemetry_cmd.py tests/telemetry/test_usage_error_report.py tests/ai/mcp/test_mcp_tool_listing.py -q && uv run devops docs check`

## 2. The artifacts (documents)

- [x] 2.1 Validate the change artifacts and specs.
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
