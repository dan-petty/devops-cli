## 1. Implement row, manifests, and policy
- [x] 1.1 Update `_LARGE` in `src/devops_cli/roadmap/implement/implement_size.py` to 23Gi with the 15,438 MiB 7-day peak.
- [x] 1.2 Set `agent` memory request and limit to 23Gi in `k8s/devops/workflowtemplate-roadmap-implement.yaml` and 21Gi in `k8s/devops/workflowtemplate-stage.yaml`.
- [x] 1.3 Update `k8s/devops/roadmap-service/admissionpolicy.yaml` from `["4", "16Gi"]` to `["4", "23Gi"]`.

## 2. Tests, docs, and verification
- [x] 2.1 Update `tests/roadmap/implement/test_roadmap_implement_size.py`, `tests/k8s/test_roadmap_service_jobs_policy_size.py`, `tests/k8s/test_k8s_cluster_job.py`, and `tests/roadmap/test_roadmap_fix_checks_row.py`.
- [x] 2.2 Update `docs/CLUSTER.md` and `docs/guidelines/kubernetes.md`.
- [x] 2.3 Verify pytest, ruff, mypy, kubeconform, kube-linter, argo-lint, and openspec strict validation.
