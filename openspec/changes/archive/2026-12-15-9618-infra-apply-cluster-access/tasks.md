## 1. Cluster Manifests and Admission Policy

Kind: other.

- [x] 1.1 Add ServiceAccount, ClusterRole, and ClusterRoleBinding `devops-cli-infra-apply` in `k8s/devops/infra-apply-rbac.yaml`.
- [x] 1.2 Add ConfigMap `devops-cli-infra-kubeconfig` in `k8s/devops/configmap-infra-kubeconfig.yaml`.
- [x] 1.3 Add NetworkPolicy `runner-infra-apply-apiserver-egress` in `k8s/devops/networkpolicy-infra.yaml` and register new manifests in `k8s/devops/kustomization.yaml`.
- [x] 1.4 Update ValidatingAdmissionPolicy `roadmap-service-jobs` in `k8s/devops/roadmap-service/admissionpolicy.yaml` with `variables.infraApply`.

## 2. Job Builder, ConfigMap Rendering, and Tests

Kind: behavior.

- [x] 2.1 Update `build_job` in `src/devops_cli/k8s/cluster_job.py` to attach ServiceAccount `devops-cli-infra-apply`, volumes `infra-token` and `kubeconfig`, read-only `agent` mounts, and `KUBECONFIG` for `ServiceRow.INFRA_APPLY` only.
- [x] 2.2 Update `_apply_infra_repos` in `src/devops_cli/k8s/configmap.py` to write `kube_context: in-cluster` on each `infra.repos` entry.
- [x] 2.3 Add `tests/k8s/test_infra_apply_access.py` and update `tests/k8s/test_k8s_configmap.py` and `tests/infra/test_host_keys.py`.
