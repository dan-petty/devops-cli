# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `gh status`, `gh label list`, `gh secret list` pass-through, `cloudflare service-status` removal hint, `status --service all --emit-telemetry`, registry entries, MCP schemas, and job roles
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci test tests/commands/test_gh_passthrough_status_label_secret.py tests/telemetry/test_service_status.py`
- [x] 1.2 Implement pass-through commands, registry entries, GraphQL group, MCP restrictions, usage hint, and removal of `cloudflare service-status`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci test tests/commands/test_gh_passthrough_status_label_secret.py tests/telemetry/test_service_status.py tests/core/test_passthrough.py tests/core/test_usage_hints.py`

## 2. Documents and Snapshots

- [x] 2.1 Update MCP tool listing snapshot, regenerate CLI and MCP docs, and validate OpenSpec changes
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci --check --only format,lint,typecheck,docs,openspec`
