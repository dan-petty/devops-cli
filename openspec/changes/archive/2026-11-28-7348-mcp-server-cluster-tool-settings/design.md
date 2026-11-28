# Design: #7348 Give the MCP server the settings of its cluster tools

## Overview
`mcp-server` runs in namespace `devops` as `Deployment/mcp-server`. Giving it cluster tool access requires four coordinated pieces:

1. **Identity and RBAC**: Create `k8s/devops/mcp-server/serviceaccount.yaml` (`ServiceAccount/mcp-server` with `automountServiceAccountToken: true`) and `k8s/devops/mcp-server/clusterrole.yaml` (`ClusterRole/mcp-server` granting `get`, `list`, `watch` on `nodes` and `pods`, plus `ClusterRoleBinding/mcp-server`). Update `deployment.yaml` to set `serviceAccountName: mcp-server` and `automountServiceAccountToken: true`.
2. **Egress NetworkPolicy**: Add `NetworkPolicy/mcp-server-egress` in `k8s/devops/mcp-server/networkpolicy.yaml` allowing TCP `6443` to `0.0.0.0/0` except `169.254.169.254/32` plus `argocd` (TCP 80, 443) and `monitoring` (TCP 80, 3000), and allow `mcp-server-egress` alongside `roadmap-service-egress` and `argo-workflow-egress` in `tests/gate/k8s_checks/runner.py`.
3. **ConfigMap and Secrets**: Document `argocd.url` and `grafana.url` in `k8s/devops/configmap.example.yaml` (rendered into `devops-cli-config`), add optional `DEVOPS_CLI_ARGOCD_TOKEN` and `DEVOPS_CLI_GRAFANA_TOKEN` entries to `devops/mcp-server` in `CLUSTER_SECRETS`, and wire them as optional `secretKeyRef` env vars in `deployment.yaml` without ExternalSecrets.
4. **Cluster Probe (`devops k8s mcp-server-check`)**: Reuse `forward_service` + `fastmcp.Client` (`/planning/mcp`) and `AuthorizationV1Api` SubjectAccessReview. Separate pure result evaluation (`run_mcp_server_check`) from cluster transport so unit tests exercise every failure mode with fake clients without spawning processes.

## Alternatives Considered
- **ExternalSecret for tokens**: Rejected; ADR 0033 uses `devops k8s push-secrets` for platform secrets.
- **Namespace-scoped Role**: Rejected; `k8s_status` lists cluster-scoped `nodes`.
