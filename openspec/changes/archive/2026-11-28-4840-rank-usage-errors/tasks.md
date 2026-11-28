# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for ledger grouping, ranking, six proposal classes, threshold settings, rotated backups, window/caller/limit filters, empty/missing ledger, Loki aggregation/dry-run, no model call, MCP/dry-run registration, and 4 MiB streaming
  - Verification: `$ uv run pytest tests/telemetry/test_usage_error_report.py`
- [x] 1.2 Add `usage_errors_min_count` and `usage_errors_min_days` to `TelemetryConfig`, implement `src/devops_cli/telemetry/usage_error_report.py`, add `devops telemetry usage-errors` with `@dry_run_class("request-plan")`, and register its read-only MCP row
  - Verification: `$ uv run pytest tests/telemetry/test_usage_error_report.py tests/invariants/test_dry_run_class_ratchet.py tests/ai/mcp/test_mcp_exposure_table.py`

## 2. Documents

- [x] 2.1 Add telemetry help/messages strings, update MCP tool snapshot if needed, regenerate CLI/config reference documentation, and pass static CI gates
  - Verification: `$ uv run devops docs generate && uv run devops ci --check --only format,lint,typecheck,docs,openspec,test-tree,startup-imports,security,swallowed-failures,constructs,domain`
