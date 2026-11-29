# Proposal: #5230

## Why

The `devops argo cd` command group exposes `apps` and `status`, which diverge from the Argo CD REST API route words (`/api/v1/applications` and `/api/v1/applications/{name}`), while top-level `argo sync`, `argo fleet sync`, and `argo gitops` duplicate paths under `argo cd`. Aligning command names to API routes and keeping one canonical path per operation eliminates ambiguous entry points and keeps the MCP surface consistent (ADR 0037).

## What Changes

- Rename `devops argo cd apps` to `devops argo cd applications`, rename `status` to `get`, and move `bootstrap-gitops` and `retire-helm-records` into `devops argo cd applications`.
- Remove duplicate top-level aliases `devops argo sync`, `devops argo fleet`, and `devops argo gitops`, retaining `devops argo cd fleet sync` and `devops argo cd gitops`.
- Update `CONST_MCP_EXPOSURE_TABLE` (`argo_cd_applications_list`, `argo_cd_applications_get`, `argo_cd_fleet_sync`), `src/devops_cli/roadmap/tools.py`, `src/devops_cli/ai/tools/registry.py`, `src/devops_cli/k8s/mcp_server_check.py`, and MCP snapshots.
- Add `tests/commands/test_api_command_names.py` to derive single-route command paths from dry-run plans for `argo cd` and cite it in `CONTRIBUTING.md`.
- Update documentation, CLI reference, knowledge base files, and tests referencing removed Argo CD command paths.

## Capabilities

### Modified Capabilities

- `argo-cd-apps-list`: Reflect the renamed command `devops argo cd applications list`.

### New Capabilities

- `argo-cd-route-names`: Enforce route-aligned command paths for `devops argo cd applications`, single-path ownership under `devops argo cd`, synchronized MCP exposure, and automated API route-to-command verification.

## Impact

- Old aliases (`argo cd apps ...`, `argo sync`, `argo fleet`, `argo gitops`) exit 2 per the pre-1.0 zero-backwards-compatibility policy.
- Planning-role MCP toolsets and CLI/KB documentation reference the new `argo cd applications` and `argo cd fleet sync` paths.

## Feasibility

Verified directly against `src/devops_cli/commands/argo.py`, `src/devops_cli/argo/argo_plans.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/tools.py`, and `docs/adr/0037-tool-commands-mirror-and-pass-through-options.md`. Note that while the original issue text cited ADR 0026, the active repository ADR governing API route command naming is ADR 0037. Dependency `#6597` is closed and `#5229` has no file overlap once regenerated.

## Existing Tool Considered

Reuses the existing Argo CD REST API client, `plan_argocd_*` dry-run builders, and `PlannedRequest` inspection for `tests/commands/test_api_command_names.py` with zero new runtime dependencies (hand-writing a separate route parser was rejected as redundant).
