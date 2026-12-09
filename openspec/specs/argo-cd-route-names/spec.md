# argo-cd-route-names Specification

## Purpose

Aligns `devops argo cd` subcommands with the Argo CD REST API routes (`/api/v1/applications`, `/api/v1/applications/{name}`, `/api/v1/applications/{name}/sync`), keeps one canonical command path per operation, and updates MCP and documentation references.

## Requirements

### Requirement: Applications commands match Argo CD REST API routes

`devops argo cd applications list`, `devops argo cd applications get <name>`, and `devops argo cd applications sync <name> [--prune] [--force]` SHALL map to `GET /api/v1/applications`, `GET /api/v1/applications/{name}`, and `POST /api/v1/applications/{name}/sync` with `prune` and `strategy.apply.force` body fields, and send zero requests under `--dry-run`.

#### Scenario: Dry-run output prints expected routes and payloads

- **WHEN** tests run `devops argo cd applications list --dry-run`, `devops argo cd applications get demo --dry-run`, and `devops argo cd applications sync demo --prune --force --dry-run`
- **THEN** all three exit 0 with the matching HTTP method, `/api/v1/applications` path, sync JSON fields, and zero network calls

### Requirement: Removed alias command paths are rejected

`devops argo cd apps list` *(example)*, `devops argo cd apps status` *(example)*, `devops argo cd apps sync` *(example)*, `devops argo sync` *(example)*, `devops argo fleet sync` *(example)*, and `devops argo gitops` *(example)* SHALL exit 2, while `devops argo cd fleet sync` and `devops argo cd gitops` SHALL remain intact alongside moved project verbs `devops argo cd applications bootstrap-gitops` and `devops argo cd applications retire-helm-records`.

#### Scenario: Removed paths fail with exit code 2 while retained paths work

- **WHEN** tests invoke `--help` on removed paths and `--dry-run` on `devops argo cd applications bootstrap-gitops`, `devops argo cd applications retire-helm-records`, `devops argo cd fleet sync`, and `devops argo cd gitops`
- **THEN** removed paths exit 2 and retained paths exit 0

### Requirement: MCP exposure, planning role, and API command name check reflect renamed paths

`CONST_MCP_EXPOSURE_TABLE` and `src/devops_cli/roadmap/tools.py` SHALL register `argo_cd_applications_list`, `argo_cd_applications_get`, and `argo_cd_fleet_sync`, with `argo_cd_applications_list` and `argo_cd_applications_get` descriptions starting with `devops argo cd applications `, and `tests/commands/test_api_command_names.py` SHALL validate `argo cd` route-derived names while rejecting `argo cd apps list` against `GET /api/v1/applications`.

#### Scenario: API name check and MCP suites validate

- **WHEN** tests run `tests/commands/test_api_command_names.py`, `tests/ai/mcp/test_mcp_tool_registry.py`, and `tests/ai/mcp/test_mcp_exposure_table.py`
- **THEN** all assertions pass with zero stale Argo CD tool names
