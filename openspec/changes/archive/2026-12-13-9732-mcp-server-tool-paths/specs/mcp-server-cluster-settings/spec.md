## ADDED Requirements

### Requirement: Cluster tool egress ports
The egress NetworkPolicy of `mcp-server` SHALL name the container ports of the cluster tools: TCP 8080 in namespace `argocd`, and TCP 3000 and 9090 in namespace `monitoring`.

#### Scenario: Argo CD answers through its Service
- **WHEN** an agent runs `kubectl exec mcp-egress-probe -n devops -- curl -sS -o /dev/null -w '%{http_code}' http://argocd-server.argocd.svc/healthz` in a throwaway pod that only a copy of the egress policy selects
- **THEN** the command prints `200`.

### Requirement: Prometheus setting
The `mcp-server` Deployment SHALL set `DEVOPS_CLI_PROMETHEUS_URL` to Service `prometheus-server` in namespace `monitoring` on TCP 9090.

#### Scenario: Live probe
- **WHEN** `devops k8s mcp-server-check` runs after the release and the ingress of `monitoring` admits `devops/mcp-server`
- **THEN** the row `prometheus_query` is ok.

## MODIFIED Requirements

### Requirement: Read-only cluster role
The ClusterRole `mcp-server` of the `mcp-server` ServiceAccount SHALL grant only `get`, `list` and `watch` on `nodes` and `pods`. RoleBinding `mcp-server-pod-logs` SHALL grant `get` on `pods/log` through ClusterRole `mcp-server-pod-logs` in namespace `devops` only.

#### Scenario: Manifest check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the ClusterRole, ClusterRoleBinding and RoleBinding manifests.
- **THEN** The check exits 0.

#### Scenario: Pod logs of namespace devops only
- **WHEN** an agent runs `kubectl auth can-i get pods --subresource=log --as=system:serviceaccount:devops:mcp-server -n devops`, and the same command with `-n kube-system`, after the Argo CD sync of the release
- **THEN** the first command prints `yes` and the second prints `no`.

### Requirement: Cluster tool probe
The command `devops k8s mcp-server-check` SHALL call `k8s_status`, `k8s_pods`, `argo_cd_applications_list`, `grafana_dashboards_list` and `prometheus_query` (with `expr` `vector(1)`), exit non-zero when one returns a settings error, and exit 0 when all five return data, the service account cannot delete pods and the service account can get `pods/log`.

#### Scenario: Settings error
- **WHEN** `grafana_dashboards_list` returns a settings error and the other four tools return data.
- **THEN** The check exits non-zero and prints the tool name and the error text.

#### Scenario: All tools return data
- **WHEN** All five tools return data, deleting pods is denied and getting `pods/log` is allowed.
- **THEN** The check exits 0 and prints one line for each tool.

#### Scenario: Delete allowed
- **WHEN** An authorization client reports `delete` on `pods` is allowed for the `mcp-server` ServiceAccount in namespace `devops`.
- **THEN** The check exits non-zero and prints `delete` and `pods`.

#### Scenario: Pod logs denied
- **WHEN** An authorization client reports `get` on `pods/log` is denied for the `mcp-server` ServiceAccount in namespace `devops`.
- **THEN** The check exits non-zero and prints `get` and `pods/log`.

#### Scenario: Forbidden read
- **WHEN** A tool returns `Forbidden: cannot list resource "nodes"`.
- **THEN** The check exits non-zero and prints `list` and `nodes`.
