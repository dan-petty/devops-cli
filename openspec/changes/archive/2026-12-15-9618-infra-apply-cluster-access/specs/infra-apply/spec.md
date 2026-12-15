## ADDED Requirements

### Requirement: Scoped identity and cluster access for the infra-apply agent
The `infra-apply` runner Job SHALL use ServiceAccount `devops-cli-infra-apply` (`automountServiceAccountToken: false`) with least-privilege RBAC for `src/devops_cli/infra/nodes.py`, a projected 3600-second token volume (`infra-token`), and ConfigMap volume `kubeconfig`, mounted read-only with `KUBECONFIG` on `agent` only.

#### Scenario: Only the infra-apply agent receives cluster access
- **WHEN** `runner_job` builds Jobs from `cronjob-runner.yaml` for `infra-apply` and for other runner rows
- **THEN** only `infra-apply` uses ServiceAccount `devops-cli-infra-apply`, adds volumes `infra-token` and `kubeconfig`, and mounts them read-only with `KUBECONFIG=/etc/devops-cli/kubeconfig/config` on `agent` only; `prepare`, `publish`, and every other row keep `devops-cli` with no cluster access

#### Scenario: New manifests pass Kubernetes schema validation
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs on `k8s/devops`
- **THEN** the command exits 0 with no schema errors for the RBAC, kubeconfig ConfigMap, NetworkPolicy, and admission policy manifests

### Requirement: Admission policy and egress isolation for infra-apply
ValidatingAdmissionPolicy `roadmap-service-jobs` SHALL admit `devops-cli-infra-apply`, `infra-token`, `kubeconfig`, and `KUBECONFIG` solely on `agent` of `roadmap-infra-apply` Jobs, NetworkPolicy `runner-infra-apply-apiserver-egress` SHALL permit TCP 6443 egress solely to `roadmap-infra-apply` Job pods, and the rendered Service ConfigMap SHALL set `kube_context: in-cluster` on every `infra.repos` entry.

#### Scenario: Admission policy enforces row and container boundaries
- **WHEN** `roadmap-service-jobs` CEL validations evaluate the built `infra-apply`, `infra-plan`, and `implement` Jobs and tampered variants
- **THEN** real Jobs pass every validation, while `devops-cli-infra-apply`, `infra-token`, `kubeconfig`, or `KUBECONFIG` on another row or container and `devops-cli` on `infra-apply` are refused

#### Scenario: Service ConfigMap writes in-cluster kube context
- **WHEN** `render_devops_configmap_content` renders `infra.repos` entries
- **THEN** each rendered entry carries `kube_context: in-cluster` and omits any local workstation context name
