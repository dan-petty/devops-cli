# Proposal: #7348

## Why
Tools of the `planning` role in the deployed `mcp-server` pod fail with settings errors (`Kubernetes client configuration is not available`, `ArgoCD URL not configured`, `Grafana URL not configured`) because the pod runs without a service account token, ClusterRole, API server egress, or Argo CD and Grafana settings.

## What Changes
- Add a dedicated `ServiceAccount` (`mcp-server`, `automountServiceAccountToken: true`), read-only `ClusterRole` (`nodes` and `pods`, verbs `get`, `list`, `watch`), and `ClusterRoleBinding` under `k8s/devops/mcp-server/`, registered in `kustomization.yaml` and `PRODUCT_MANIFESTS_BY_STACK["devops"]`.
- Update `k8s/devops/mcp-server/deployment.yaml` to run as `mcp-server`, mount its service account token, and read optional `DEVOPS_CLI_ARGOCD_TOKEN` and `DEVOPS_CLI_GRAFANA_TOKEN` from `devops/mcp-server` (`devops k8s push-secrets`), while URLs resolve from `devops-cli-config` (`k8s/devops/configmap.example.yaml`).
- Add `mcp-server-egress` `NetworkPolicy` allowing TCP `6443` to the Kubernetes API server and cluster egress to `argocd` and `monitoring`, updating `tests/gate/k8s_checks/runner.py`.
- Add `devops k8s mcp-server-check` to call `k8s_status`, `k8s_pods`, `argo_cd_apps_list`, and `grafana_dashboards_list`, inspect `Forbidden` verb/resource errors, and verify via SubjectAccessReview that the `mcp-server` account cannot delete pods in `devops`.

## Capabilities
- `mcp-server-cluster-settings`: Cluster RBAC, network egress, Push-Secrets credentials, and `devops k8s mcp-server-check` probe for the deployed MCP server.

## Impact
- `k8s/devops/mcp-server/*`, `k8s/devops/configmap.example.yaml`
- `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/commands/k8s/stack_lifecycle.py`
- `src/devops_cli/k8s/mcp_server_check.py`, `src/devops_cli/commands/k8s/mcp_server_check.py`, `src/devops_cli/commands/k8s/__init__.py`
- `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/help.py`

## Feasibility
Confirmed against `origin/main`: `KubernetesClientSource.connect` (`src/devops_cli/k8s/api.py:167-222`) already falls back to `InClusterConfigLoader` when no kubeconfig context matches; `mcp-server` runs in `devops` (`k8s/devops/mcp-server/deployment.yaml`); `argo.credentials` and `commands.grafana` read `argocd.url`/`DEVOPS_CLI_ARGOCD_TOKEN` and `grafana.url`/`DEVOPS_CLI_GRAFANA_TOKEN`; and `service_probe.forward_service` + `fastmcp.Client` handle cluster port-forwarding and MCP calls.

## Existing Tool Considered
Reuses `kubernetes` (`InClusterConfigLoader`, `AuthorizationV1Api`), `fastmcp.Client` over streamable HTTP, and `devops_cli.k8s.service_probe.forward_service`. Only the manifests, `push-secrets` entries, and thin probe wiring (~20k tokens) are added.
