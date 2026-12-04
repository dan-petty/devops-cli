# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for renamed `vault` CLI commands, removed old paths (exit 2), `vault` route matching in `test_api_command_names.py`, and renamed MCP tools `vault_health` and `vault_read`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/commands/test_api_command_names.py tests/commands/test_vault_cmd.py tests/commands/test_valkey_vault_dry_run.py tests/ai/mcp/test_mcp_tool_secrets.py tests/ai/mcp/test_mcp_tool_registry.py`
- [x] 1.2 Rename `vault` CLI commands, dry-run planners, MCP exposure/restriction/path-confinement entries, and `resource://vault/status` target
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/commands/test_api_command_names.py tests/commands/test_vault_cmd.py tests/commands/test_valkey_vault_dry_run.py tests/security/test_vault_broker.py tests/commands/test_cli_format_adoption.py tests/ai/mcp/test_mcp_exposure_table.py tests/ai/mcp/test_mcp_tool_secrets.py tests/ai/mcp/test_mcp_tool_registry.py tests/ai/mcp/test_path_confinement.py tests/ai/mcp/test_mcp_prompts_and_resources.py`
- [x] 1.3 Update MCP tool listing snapshot (`--snapshot-update`)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/mcp/test_mcp_tool_listing.py -n 0`

## 2. Documents

- [x] 2.1 Update `SECURITY.md`, regenerate CLI/MCP docs with `devops docs generate`, and verify static checks (`ruff`, `mypy`, `ty`, `devops docs check`, `devops openspec check`)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check && UV_COMPILE_BYTECODE=0 uv run devops openspec check`
