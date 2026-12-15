# Design

## Decisions

- **Single-namespace command**: `devops k8s events --namespace <name>` queries `CoreV1Api.list_namespaced_event(namespace=ns)` (defaulting to `default`) via `KubernetesService.list_events`, masks secrets in messages and errors, and prints a Rich table (`Type`, `Reason`, `Object`, `Count`, `Age`, `Message`).
- **Read-only MCP exposure and planning role**: Add `(("k8s", "events"), 30.0, True, False)` to `CONST_MCP_EXPOSURE_TABLE` and `"k8s_events"` to `TOOLS` under `_PLANNING`, matching `k8s_pods`.
- **RBAC parity**: Add `"events"` to `ClusterRole mcp-server` alongside `"nodes"` and `"pods"` with read-only verbs only.

## Rejected alternatives

- **Expose `kubectl get events` via subprocess**: Violates project convention of using `KubernetesService` in-process `CoreV1Api` for cluster reads (`list_pods`).
- **List events across all namespaces by default**: Returns noisier output and widens scope beyond one namespace as requested by `#9903`.
