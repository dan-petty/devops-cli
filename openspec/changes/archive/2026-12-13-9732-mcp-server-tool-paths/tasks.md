# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the check calls `prometheus_query` with `vector(1)`, makes 2 access reviews, and fails and names `get` and `pods/log` when the review of `pods/log` is denied.
  - Verification: `$ uv run pytest -q tests/commands/k8s/test_k8s_mcp_server_check.py`
- [x] 1.2 Add `prometheus_query` and `TOOL_ARGUMENTS`, and the review `check_service_account_reads_pod_logs`.
  - Verification: `$ uv run pytest -q tests/commands/k8s/test_k8s_mcp_server_check.py`

## 2. Manifests

- [x] 2.1 Set the egress pod ports (8080 to `argocd`, 3000 and 9090 to `monitoring`), `DEVOPS_CLI_PROMETHEUS_URL`, and `get` on `pods/log` in namespace `devops` through RoleBinding `mcp-server-pod-logs`.
  - Verification: `$ kubectl kustomize k8s/devops/mcp-server | kubectl apply --dry-run=server -f -`
- [x] 2.2 Start a throwaway pod in namespace `devops` with a copy of the new egress policy, and open TCP to Services `argocd-server` (80), `grafana` (80) and `prometheus-server` (9090). Limit: `argocd-server` opens. Delete the pod and the policy copy after the check.

## Workflow follow-up

- Pending an agent: after dan-petty/homelab#1417 and the release of this change are live, run `devops k8s mcp-server-check` and the two `kubectl auth can-i` commands of the spec scenario "Pod logs of namespace devops only"; the review agent posts the report on #9732 in one comment. Limit: the rows of `k8s_status`, `k8s_pods`, `grafana_dashboards_list` and `prometheus_query` are ok, the row `argo_cd_applications_list` shows HTTP 401 and no connection error, and `can-i` prints `yes` for `devops` and `no` for `kube-system`. The Argo CD row needs the read-only token of #9750, and the check exits 0 only after it.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
