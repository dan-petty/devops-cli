# Tasks

## 1. Behavior

- [x] 1.1 Write failing-first tests for `devops k8s events --namespace <name>` (API double returning two events in target namespace and zero from other namespaces) and planning-role `k8s_events`
  - Verification: `$ uv run pytest -q tests/commands/k8s/test_k8s.py tests/ai/mcp/test_mcp_roles.py -k k8s_events`
- [x] 1.2 Implement `list_events`, `plan_k8s_events`, `events_cmd`, `CONST_MCP_EXPOSURE_TABLE` entry, `TOOLS["k8s_events"]`, and `ClusterRole mcp-server` `events` resource
  - Verification: `$ uv run pytest -q tests/commands/k8s/test_k8s.py tests/ai/mcp/test_mcp_roles.py tests/ai/mcp/test_mcp_tool_registry.py tests/ai/mcp/test_mcp_tool_listing.py`

## 2. Documents

- [x] 2.1 Regenerate CLI and MCP documentation and verify `docs-check` passes
  - Verification: `$ uv run devops docs generate && uv run pre-commit run docs-check --hook-stage manual --all-files`
