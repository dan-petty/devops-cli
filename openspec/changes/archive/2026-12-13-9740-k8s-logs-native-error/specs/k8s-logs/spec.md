## ADDED Requirements

### Requirement: The kubectl reads of a pod reach its API server
Each kubectl child of `devops k8s logs` and of the runner of the `devops k8s` commands SHALL get `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` from the environment. kubectl then uses the ServiceAccount of a pod that has no kubeconfig. When the native read of one pod fails, the command SHALL run `kubectl logs`, which picks the default container and the namespace of the context.

#### Scenario: Each kubectl read gets the in-cluster address
- **WHEN** `uv run pytest -q tests/commands/k8s/test_k8s_logs_native.py -k in_cluster_address` makes the native read fail with 403, and runs `devops k8s logs` for one pod, with `--follow`, and for a LogQL query with no Loki
- **THEN** each `kubectl logs` child may take exactly the two keys from the environment.

#### Scenario: kubectl keeps its defaults
- **WHEN** `uv run pytest -q tests/commands/k8s/test_k8s_logs_native.py -k defaults_to_kubectl` makes the native read of pod `web-0` fail with 400
- **THEN** the command runs `kubectl logs web-0 --tail=50` with no `--container` and exits 0.

#### Scenario: The MCP tool names the cause
- **WHEN** after the release, an agent sends 2 JSON-RPC `tools/call` requests for `k8s_logs` to `/planning/mcp`, with curl through `kubectl -n devops port-forward svc/mcp-server 18001:8001`. The first names pod `no-such-pod` in namespace `devops`. The second names the first pod with label `k8s-app=kube-dns` in namespace `kube-system`
- **THEN** the first text holds `NotFound`, the second holds `Forbidden`, and neither holds `localhost:8080`. kubectl reads the pod object before its logs, and the ServiceAccount can read pods in each namespace but logs only in `devops`.
