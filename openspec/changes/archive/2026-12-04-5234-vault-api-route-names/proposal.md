# Proposal: #5234

## Why
Issue #5234 aligns `devops vault` command names and their MCP tools with Vault HTTP API routes per ADR 0037.

## What Changes
- Rename six `devops vault` CLI commands:
  - `vault status` -> `vault health` (`GET /v1/sys/health`)
  - `vault get` -> `vault read` (`GET /v1/<path>`)
  - `vault set` -> `vault write` (`POST /v1/<path>`)
  - `vault logout` -> `vault token revoke-self` (`POST /v1/auth/token/revoke-self`)
  - `vault leases --revoke <id>` -> `vault leases revoke <lease_id>` (`POST /v1/sys/leases/revoke`, remove `--revoke`)
  - `vault audit` -> `vault audit-log` (local audit trail)
- Retain `vault sync` and `vault login --method`.
- Update `CONST_MCP_EXPOSURE_TABLE`, `_PATH_PARAM_RESTRICTIONS`, `NOT_A_FILE_PATH`, `resource://vault/status`, and tool snapshots from `vault_get`/`vault_status` to `vault_read`/`vault_health`.
- Add a `vault` route-name test case (`GET /v1/sys/health` -> `devops vault health`) in `tests/commands/test_api_command_names.py`.
- Update `SECURITY.md`, generated CLI/MCP docs, OpenSpec specs, and existing tests.

## Capabilities

### Modified Capabilities
- `command-dry-run-class`: Update `vault-request-plans` and `vault-no-external-request` command paths.
- `mcp-tool-secrets`: Update `vault_get`/`vault_set`/`vault_status` references to `vault_read`/`vault_write`/`vault_health`.
- `mcp-tool-path-confinement`: Update `vault_get.path` to `vault_read.path`.
- `vault-status`: Update `devops vault status` and `vault_status` to `devops vault health` and `vault_health`.
- `vault-lease-lifecycle`: Update `devops vault leases --revoke` to `devops vault leases revoke <lease-id>`.

## Impact
- Breaking CLI command renames and MCP tool renames (`vault_get` -> `vault_read`, `vault_status` -> `vault_health`); old paths exit with code 2.
- Affected files span `src/devops_cli/commands/vault.py`, `src/devops_cli/security/vault_plans.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/ai/mcp/`, `SECURITY.md`, generated docs, and tests.

## Feasibility
Verified against `src/devops_cli/commands/vault.py`, `src/devops_cli/security/vault_plans.py`, `src/devops_cli/ai/mcp/`, and `tests/commands/test_api_command_names.py`.

## Existing Tool Considered
No open, maintained tool renames existing Typer CLI commands and project MCP tables to match HashiCorp Vault HTTP routes. Editing existing code incurs zero new module cost.
