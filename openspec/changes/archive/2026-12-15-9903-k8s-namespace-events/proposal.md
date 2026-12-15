# Proposal: #9903

## Why

A chat user cannot read Kubernetes events for a namespace. The CLI has no `devops k8s events` command, and the planning MCP role server has no `k8s_events` tool.

## What Changes

- Add `KubernetesService.list_events(namespace=...)` calling `CoreV1Api.list_namespaced_event`.
- Add `devops k8s events --namespace <name>` (with `--dry-run` request planning via `plan_k8s_events`) printing a table of events for one namespace and exiting 0.
- Expose `("k8s", "events")` in `CONST_MCP_EXPOSURE_TABLE` (`read_only=True`) and register `k8s_events` in `TOOLS` with the planning holder (`_PLANNING`).
- Grant read-only `events` listing on `ClusterRole mcp-server` (`k8s/devops/mcp-server/clusterrole.yaml`).
- Regenerate `docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md`, `docs/commands/k8s.md`, and the MCP tool listing snapshot.

## Capabilities

- **Modified**: `mcp-role-endpoint-tools` — adds `devops k8s events` and planning-role MCP tool `k8s_events`.

## Impact

- Users and `/planning/mcp` chat clients can inspect namespace Kubernetes events read-only without needing write verbs or Secret access.

## Feasibility

Verified against `src/devops_cli/k8s/service.py`, `src/devops_cli/k8s/api.py` (`list_namespaced_event` already declared on `CoreApi` and `FakeCoreApi`), `src/devops_cli/commands/k8s/diagnostics.py`, `src/devops_cli/roadmap/tools.py`, and `k8s/devops/mcp-server/clusterrole.yaml`.

## Existing Tool Considered

Uses the in-process `kubernetes` Python client (`CoreV1Api.list_namespaced_event`) already used by `KubernetesService.list_pods` (`src/devops_cli/k8s/service.py`). Adds no new dependency; building the command wrapper and registry entry takes ~1,500 tokens and under one hour.
