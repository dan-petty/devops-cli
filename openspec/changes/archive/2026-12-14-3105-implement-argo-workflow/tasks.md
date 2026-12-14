# Tasks

## 1. Manifests and admission policy

- [x] 1.1 Add WorkflowTemplate `k8s/devops/workflowtemplate-roadmap-implement.yaml` and register it in `k8s/devops/kustomization.yaml` and `tests/k8s/test_devops_jobs_llm_key.py`
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files && uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [x] 1.2 Add `patch` on `workflows` to `k8s/devops/roadmap-service/role.yaml` and `UPDATE` rules to `k8s/devops/roadmap-service/admissionpolicy-workflows.yaml`
  - Verification: `$ uv run pytest tests/k8s/test_k8s_cluster_job.py`

## 2. Service submission, deadline management, and probe

- [x] 2.1 Add `implement_workflow` / `implement_workflow_arguments` in `src/devops_cli/k8s/cluster_job.py` and `patch_workflow` / `has_running_pod` / active-pod selection in `src/devops_cli/k8s/cluster_job_api.py`
  - Verification: `$ uv run pytest tests/k8s/test_k8s_cluster_job.py tests/k8s/test_k8s_cluster_job_api.py`
- [x] 2.2 Submit implement Argo Workflows in `implement_submit.py`, manage Workflow deadlines and stalls in `implement_deadline.py`, and dry-run probe implement Workflows in `job_probe.py`
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_submit.py tests/roadmap/implement/test_roadmap_implement_deadline.py tests/roadmap/test_roadmap_job_probe.py tests/k8s/test_roadmap_service_jobs_policy_size.py`

## 3. Documents

- [x] 3.1 Update `docs/CLUSTER.md` and `k8s/README.md` for `roadmap-implement`, RBAC `patch`, and Workflow UPDATE admission rules
  - Verification: `$ uv run devops docs check`
