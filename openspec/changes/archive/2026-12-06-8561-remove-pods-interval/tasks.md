# Tasks

## 1. Behavior

- [x] 1.1 Write failing test `test_k8s_pods_rejects_removed_interval_option`
  - Verification: `$ uv run pytest -n 0 -q tests/commands/k8s/test_k8s.py -k test_k8s_pods_rejects_removed_interval_option`
- [x] 1.2 Remove `--interval` option, `HELP.k8s.interval`, and MCP deny entry
  - Verification: `$ uv run pytest -n 0 -q tests/commands/k8s/test_k8s.py tests/ai/mcp/test_mcp_tool_schemas.py`

## 2. Documents

- [x] 2.1 Regenerate `docs/commands/k8s.md` and run `uv run devops docs check`
  - Verification: `$ uv run devops docs check`
