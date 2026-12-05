## MODIFIED Requirements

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
