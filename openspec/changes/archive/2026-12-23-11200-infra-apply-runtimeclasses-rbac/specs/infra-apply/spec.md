## MODIFIED Requirements

### Requirement: Scoped identity and cluster access for the infra-apply agent
The `infra-apply` runner Job SHALL use ServiceAccount `devops-cli-infra-apply` (`automountServiceAccountToken: false`) with least-privilege RBAC for `src/devops_cli/infra/nodes.py` (including `get` and `list` on `runtimeclasses` in `node.k8s.io`), a projected 3600-second token volume (`infra-token`), and ConfigMap volume `kubeconfig`, mounted read-only with `KUBECONFIG` on `agent` only.

#### Scenario: Only the infra-apply agent receives cluster access
- **WHEN** `runner_job` builds Jobs from `cronjob-runner.yaml` for `infra-apply` and for other runner rows
- **THEN** only `infra-apply` uses ServiceAccount `devops-cli-infra-apply`, adds volumes `infra-token` and `kubeconfig`, and mounts them read-only with `KUBECONFIG=/etc/devops-cli/kubeconfig/config` on `agent` only; `prepare`, `publish`, and every other row keep `devops-cli` with no cluster access

#### Scenario: Every kubectl get in infra/nodes.py is covered by the ClusterRole
- **WHEN** `test_every_kubectl_get_in_cluster_is_allowed_by_infra_apply_rbac` parses every `("get", ...)` tuple in `src/devops_cli/infra/nodes.py` and checks `ClusterRole/devops-cli-infra-apply`
- **THEN** every required resource and verb (including `list` on `node.k8s.io/runtimeclasses`) is permitted

#### Scenario: New manifests pass Kubernetes schema validation
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs on `k8s/devops`
- **THEN** the command exits 0 with no schema errors for the RBAC, kubeconfig ConfigMap, NetworkPolicy, and admission policy manifests
