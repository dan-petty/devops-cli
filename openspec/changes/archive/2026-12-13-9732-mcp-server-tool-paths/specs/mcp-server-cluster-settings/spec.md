## ADDED Requirements

### Requirement: Cluster tool egress ports
The egress NetworkPolicy of `mcp-server` SHALL name the container ports of the cluster tools: TCP 8080 in namespace `argocd`, and TCP 3000 and 9090 in namespace `monitoring`.

#### Scenario: Argo CD answers through its Service
- **WHEN** a pod with a copy of the egress policy opens TCP to Service `argocd-server` in namespace `argocd` on port 80
- **THEN** the connection opens.

### Requirement: Prometheus setting
The `mcp-server` Deployment SHALL set `DEVOPS_CLI_PROMETHEUS_URL` to Service `prometheus-server` in namespace `monitoring` on TCP 9090.

#### Scenario: Live probe
- **WHEN** `devops k8s mcp-server-check` runs after the release and the ingress of `monitoring` admits `devops/mcp-server`
- **THEN** the row `prometheus_query` is ok.

## MODIFIED Requirements

### Requirement: Read-only cluster role
The ClusterRole of the `mcp-server` ServiceAccount SHALL grant only `get`, `list` and `watch` on `nodes` and `pods`, and `get` on `pods/log`.

#### Scenario: Manifest check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the ClusterRole and ClusterRoleBinding manifests.
- **THEN** The check exits 0.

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
