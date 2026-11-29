# Tasks

## 1. Rename Argo CD commands and update API name checks

Kind: behavior.

- [x] 1.1 Write failing tests in `tests/commands/test_api_command_names.py` and update Argo CD CLI, MCP, and readiness tests for `devops argo cd applications list|get|sync`, removed aliases exiting 2, `argo_cd_applications_list`, `argo_cd_applications_get`, and `argo_cd_fleet_sync`.
  - Verification: `uv run pytest -n 0 tests/commands/test_api_command_names.py`
- [x] 1.2 Rename `argo cd apps` to `applications`, rename `status` to `get`, remove top-level `argo sync`, `argo fleet`, and `argo gitops` aliases, update `CONST_MCP_EXPOSURE_TABLE`, `src/devops_cli/roadmap/tools.py`, `src/devops_cli/ai/tools/registry.py`, `src/devops_cli/ai/mcp/server.py`, `src/devops_cli/k8s/mcp_server_check.py`, `src/devops_cli/k8s/environment.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/config/settings.py`, and `src/devops_cli/roadmap/project_review/readiness.py`.
  - Verification: `uv run pytest -n 0 tests/commands/test_argo.py tests/commands/test_argo_apps_status.py tests/commands/test_argo_dry_run.py tests/commands/test_api_command_names.py tests/argo/test_argo_fleet.py tests/argo/test_argo_gitops.py`
- [x] 1.3 Regenerate the FastMCP tool listing snapshot and run MCP exposure and registry test suites.
  - Verification: `uv run pytest -n 0 tests/ai/mcp/test_mcp_tool_registry.py tests/ai/mcp/test_mcp_exposure_table.py tests/ai/mcp/test_mcp_tool_listing.py`

## 2. Update documentation and verify gates

Kind: other.

- [x] 2.1 Update `CONTRIBUTING.md`, hand-written docs, knowledge base pages, and regenerate `docs/CLI_REFERENCE.md`, `docs/commands/argo.md`, `docs/MCP_TOOLS.md`, `docs/CONFIGURATION.md`, and `docs/ENV_VARS.md`.
  - Verification: `uv run devops ci docs`
