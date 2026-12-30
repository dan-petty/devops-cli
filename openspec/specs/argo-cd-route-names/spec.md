# argo-cd-route-names Specification

## Purpose

Aligns `devops argo cd` subcommands with the Argo CD REST API routes (`/api/v1/applications`, `/api/v1/applications/{name}`, `/api/v1/applications/{name}/sync`), keeps one canonical command path per operation, and updates MCP and documentation references.

## Requirements

### Requirement: Applications commands match Argo CD REST API routes

`devops argo cd applications list`, `devops argo cd applications get <name>`, and `devops argo cd applications sync <name> [--prune] [--force]` SHALL map to `GET /api/v1/applications`, `GET /api/v1/applications/{name}`, and `POST /api/v1/applications/{name}/sync` with `prune` and `strategy.apply.force` body fields, and send zero requests under `--dry-run`.

#### Scenario: Dry-run output prints expected routes and payloads

- **WHEN** tests run `devops argo cd applications list --dry-run`, `devops argo cd applications get demo --dry-run`, and `devops argo cd applications sync demo --prune --force --dry-run`
- **THEN** all three exit 0 with the matching HTTP method, `/api/v1/applications` path, sync JSON fields, and zero network calls

### Requirement: Project verbs of Argo CD keep their command paths

`devops argo cd fleet sync` and `devops argo cd gitops` SHALL remain intact alongside moved project verbs `devops argo cd applications bootstrap-gitops` and `devops argo cd applications retire-helm-records`.

#### Scenario: Retained paths work

- **WHEN** tests invoke `--help` on `devops argo cd fleet sync` and `devops argo cd gitops`, and `--dry-run` on `devops argo cd applications bootstrap-gitops` and `devops argo cd applications retire-helm-records`
- **THEN** retained paths exit 0, and the dry runs send no request

### Requirement: The MCP exposure and the planning tools use the Argo CD command names

`CONST_MCP_EXPOSURE_TABLE` and `src/devops_cli/roadmap/tools.py` SHALL register `argo_cd_applications_list`, `argo_cd_applications_get`, and `argo_cd_fleet_sync`, with `argo_cd_applications_list` and `argo_cd_applications_get` descriptions starting with `devops argo cd applications `, and `tests/commands/test_api_command_names.py` SHALL validate `argo cd` route-derived names while rejecting `argo cd apps list` against `GET /api/v1/applications`.

#### Scenario: The table and the tools hold the command names

- **WHEN** a test reads the paths of `CONST_MCP_EXPOSURE_TABLE` and the names of `TOOLS` in `src/devops_cli/roadmap/tools.py`
- **THEN** the table holds `argo cd applications list`, `argo cd applications get` and `argo cd fleet sync`, and the tools hold `argo_cd_applications_list` and `argo_cd_applications_get`

#### Scenario: A command name that does not match the route

- **WHEN** the name check compares `argo cd apps list` with `GET /api/v1/applications`
- **THEN** it reports a mismatch that names `devops argo cd applications list`
