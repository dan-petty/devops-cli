# Spec Delta

## REMOVED Requirements

### Requirement: Removed alias command paths are rejected
**Reason**: It demanded that six deleted command paths exit 2. Click refuses each unknown command, so that check finds no fault of the product.
**Migration**: The requirement "Project verbs of Argo CD keep their command paths" keeps the behavior.

### Requirement: MCP exposure, planning role, and API command name check reflect renamed paths
**Reason**: Its scenario searched the tools for deleted names. A test of a deleted name finds no fault of the product.
**Migration**: The requirement "The MCP exposure and the planning tools use the Argo CD command names" keeps the behavior.

## ADDED Requirements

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
