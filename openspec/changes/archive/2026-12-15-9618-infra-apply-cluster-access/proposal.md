# Change: Give infra-apply agent cluster access

Issue: #9618

## Why

The `infra-apply` runner Job runs `devops infra apply` in the `agent` container, where the health gate and node steps execute `kubectl`. Today the Job uses ServiceAccount `devops-cli` (no RBAC), has no kubeconfig volume, no projected token, no TCP 6443 egress, and no `kube_context` in `devops-cli-config` for `infra.repos`, so every `infra-apply` Job fails at the health gate.

## What Changes

- Add `k8s/devops/infra-apply-rbac.yaml` defining ServiceAccount `devops-cli-infra-apply` (`automountServiceAccountToken: false`), least-privilege ClusterRole `devops-cli-infra-apply` (covering only the reads/writes of `src/devops_cli/infra/nodes.py` and `kubectl drain --ignore-daemonsets`, with no pod `delete` and no Secret access), and ClusterRoleBinding `devops-cli-infra-apply`.
- Add `k8s/devops/configmap-infra-kubeconfig.yaml` providing ConfigMap `devops-cli-infra-kubeconfig` with context `in-cluster` pointing to the projected `infra-token` volume (`tokenFile` and `certificate-authority`).
- Add NetworkPolicy `runner-infra-apply-apiserver-egress` in `k8s/devops/networkpolicy-infra.yaml` permitting TCP 6443 to the API server solely for pods labeled `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: roadmap-infra-apply`.
- Register the new manifests in `k8s/devops/kustomization.yaml`.
- Update ValidatingAdmissionPolicy `roadmap-service-jobs` (`k8s/devops/roadmap-service/admissionpolicy.yaml`) with variable `infraApply` so ServiceAccount `devops-cli-infra-apply`, volumes `infra-token` and `kubeconfig`, their read-only mounts, and `KUBECONFIG` are admitted solely on `agent` of `roadmap-infra-apply` Jobs and refused everywhere else.
- Update `build_job` (`src/devops_cli/k8s/cluster_job.py`) to attach the dedicated ServiceAccount, volumes, `agent`-only mounts, and `KUBECONFIG` solely for `ServiceRow.INFRA_APPLY`.
- Update `_apply_infra_repos` (`src/devops_cli/k8s/configmap.py`) to write `kube_context: in-cluster` for every `infra.repos` entry in the Service ConfigMap.
- Add unit and CEL admission policy tests in `tests/k8s/test_infra_apply_access.py` and update `tests/k8s/test_k8s_configmap.py` and `tests/infra/test_host_keys.py`.

## Impact

- Affected specs: `infra-apply`
- Affected files: `k8s/devops/infra-apply-rbac.yaml`, `k8s/devops/configmap-infra-kubeconfig.yaml`, `k8s/devops/networkpolicy-infra.yaml`, `k8s/devops/kustomization.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/k8s/configmap.py`, `tests/k8s/test_infra_apply_access.py`, `tests/k8s/test_k8s_configmap.py`, `tests/infra/test_host_keys.py`
