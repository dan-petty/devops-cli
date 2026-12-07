# mcp-server-cluster-settings Specification

## Purpose

Defines dedicated read-only Kubernetes RBAC, network egress, Argo CD and Grafana ConfigMap and Push-Secrets credential wiring for Deployment `mcp-server`, plus the `devops k8s mcp-server-check` verification command.

## Requirements

### Requirement: Dedicated service account
The `mcp-server` Deployment SHALL use a dedicated ServiceAccount in namespace `devops` with `automountServiceAccountToken: true`.

#### Scenario: Manifest check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the Deployment and ServiceAccount manifests.
- **THEN** The check exits 0.

### Requirement: Read-only cluster role
The ClusterRole of the `mcp-server` ServiceAccount SHALL grant only `get`, `list` and `watch` on `nodes` and `pods`.

#### Scenario: Manifest check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the ClusterRole and ClusterRoleBinding manifests.
- **THEN** The check exits 0.

### Requirement: API server egress
The NetworkPolicy of `mcp-server` SHALL allow TCP 6443 egress to the Kubernetes API server.

#### Scenario: Manifest check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the `mcp-server` NetworkPolicy manifest.
- **THEN** The check exits 0.

### Requirement: Argo CD and Grafana settings
The `mcp-server` Deployment SHALL read Argo CD and Grafana URL settings from the stack ConfigMap and bearer tokens from the Secret that `devops k8s push-secrets` writes, without an ExternalSecret.

#### Scenario: Manifest check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the Deployment manifest and secret generator table.
- **THEN** The check exits 0.

### Requirement: Cluster tool probe
The command `devops k8s mcp-server-check` SHALL call `k8s_status`, `k8s_pods`, `argo_cd_apps_list` and `grafana_dashboards_list`, exit non-zero when one returns a settings error, and exit 0 when all four return data and the service account cannot delete pods.

#### Scenario: Settings error
- **WHEN** `grafana_dashboards_list` returns a settings error and the other three tools return data.
- **THEN** The check exits non-zero and prints the tool name and the error text.

#### Scenario: All tools return data
- **WHEN** All four tools return data and deleting pods is denied.
- **THEN** The check exits 0 and prints one line for each tool.

#### Scenario: Delete allowed
- **WHEN** An authorization client reports `delete` on `pods` is allowed for the `mcp-server` ServiceAccount in namespace `devops`.
- **THEN** The check exits non-zero and prints `delete` and `pods`.

#### Scenario: Forbidden read
- **WHEN** A tool returns `Forbidden: cannot list resource "nodes"`.
- **THEN** The check exits non-zero and prints `list` and `nodes`.

### Requirement: An unavailable MCP server warns
Alert `McpServerUnavailable` SHALL warn when Deployment `devops/mcp-server` wants a replica and has had no available replica for 10 minutes. A Deployment set to 0 replicas MUST NOT fire it.

#### Scenario: No available replica for 10 minutes
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool unit test of the group `mcp-server`, with 1 spec replica and 0 available replicas for 10 minutes
- **THEN** the test passes: the alert fires with the severity `warning`

#### Scenario: Set to zero replicas
- **WHEN** a person sets the Deployment to 0 replicas
- **THEN** the promtool rule test shows no alert
