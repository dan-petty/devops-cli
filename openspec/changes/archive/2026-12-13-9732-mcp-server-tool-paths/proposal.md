# Proposal: #9732

## Why

#9732: four tools of the role `planning` of the deployed MCP server give an error and no data, so Open WebUI and the roadmap jobs cannot use them. #7348 gave the tools their settings, but the cluster paths stayed closed. `argo_cd_applications_list` gets `Connection refused`: `mcp-server-egress` admits namespace `argocd` on TCP 80 and 443, but a NetworkPolicy port is the port of the pod after the Service translation, and `argocd-server` listens on 8080. `prometheus_query` has no URL and no egress to TCP 9090. `k8s_logs` gets HTTP 403, because ClusterRole `mcp-server` has no `get` on `pods/log`. `grafana_dashboards_list` gets `Connection refused` at the ingress of namespace `monitoring`, which dan-petty/homelab owns.

## What Changes

- `k8s/devops/mcp-server/networkpolicy.yaml`: the egress to `argocd` is TCP 8080, and the egress to `monitoring` is TCP 3000 (Grafana) and 9090 (Prometheus). The Service ports 80 and 443, which no pod of these namespaces serves, are removed. The comment states the rule of pod ports.
- `k8s/devops/mcp-server/deployment.yaml`: `DEVOPS_CLI_PROMETHEUS_URL` names Service `prometheus-server.monitoring` on 9090, as CronJob `openrouter-reconcile` does.
- `k8s/devops/mcp-server/clusterrole.yaml`: `get` on `pods/log`.
- `devops k8s mcp-server-check` calls `prometheus_query` with `vector(1)`, and asks the API server with a SubjectAccessReview that the ServiceAccount can `get` `pods/log`. It does not call `k8s_logs`: a log line is free text, and a line with `error:` fails the error rule of a tool row.
- The change fits one pull request. The ingress of `monitoring` for `devops/mcp-server` on TCP 3000 and 9090 is a change of dan-petty/homelab.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `mcp-server-cluster-settings`: a RoleBinding adds `get` on `pods/log` in namespace `devops`; the probe adds `prometheus_query` and the review of `pods/log`; new requirements for the egress pod ports and the Prometheus setting.

## Impact

- Manifests of `k8s/devops/mcp-server/`. Argo CD applies them at the release that holds the merge commit.
- `src/devops_cli/k8s/mcp_server_check.py` and its test.
- The ServiceAccount `devops/mcp-server` can read the logs of the pods of namespace `devops`, and of no other namespace. A pod log can hold a value that a program printed. The tool is in the role `planning`, which serves each client that holds the bearer token: the roadmap pods, and Open WebUI where dan-petty/homelab admits namespace `llm` (SECURITY.md, MCP Server on the Network).

## Feasibility

Read on 2026-12-13 (devops-cli 0.341.0):

- `devops k8s mcp-server-check` fails on `argo_cd_applications_list` (`Error: [Errno 111] Connection refused`) and `grafana_dashboards_list` (`ConnectError: [Errno 111] Connection refused`).
- `kubectl -n argocd get svc argocd-server` gives ports `80->8080` and `443->8080`; the container port is 8080.
- A throwaway pod in namespace `devops` with a copy of the new egress policy opened TCP to Service `argocd-server` on 80. Grafana (Service 80, pod 3000) and `prometheus-server` (9090) gave `Connection refused`, because `monitoring-default-perimeter-ingress` admits no `mcp-server` peer.
- `kubectl auth can-i get pods --subresource=log --as=system:serviceaccount:devops:mcp-server` gives `no`. In the pod, `KubernetesService.read_pod_logs` gets HTTP 403.
- `prometheus_query` answers `Prometheus URL not configured`.
- `kubectl apply --dry-run=server` accepts the ClusterRole and the NetworkPolicy.

## Existing Tool Considered

The native Kubernetes NetworkPolicy and RBAC APIs cover the paths, and the SubjectAccessReview API of the Kubernetes client covers the probe of `pods/log`. The change builds no new tool: about 40 thousand tokens and 1 hour to build, and one review function and one tool row to keep. It deletes no internal code.
