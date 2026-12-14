# Tasks

## 1. Manifests and Admission Policies

- [x] 1.1 Replace `k8s/devops/cronjob-stage.yaml` with `k8s/devops/workflowtemplate-stage.yaml` and update `kustomization.yaml`, `kustomizeconfig.yaml`, `role.yaml`, `admissionpolicy.yaml`, and `.trivyignore.yaml`
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files && uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 2. Python Submission, Recovery, and Probing

- [x] 2.1 Switch stage submission, recovery, and job probing to WorkflowTemplate `roadmap-stage` and add `dry_run` and `ClusterJobRefusedError` handling to `ClusterJobs.create_workflow`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_job_probe.py tests/roadmap/stage/test_roadmap_stage_job_entry.py tests/roadmap/stage/test_roadmap_stage_submit.py tests/roadmap/stage/test_roadmap_stage_job.py tests/roadmap/stage/test_roadmap_stage_publish.py tests/k8s/test_k8s_cluster_job.py tests/k8s/test_roadmap_service_jobs_policy_size.py tests/commands/k8s/test_k8s_run_job.py -q`
- [x] 2.2 Verify lint and strict type checks on all modified modules
  - Verification: `$ uv run ruff check src/ tests/ && uv run mypy --strict src/devops_cli/k8s/cluster_job.py src/devops_cli/k8s/cluster_job_api.py src/devops_cli/roadmap/job_probe.py src/devops_cli/roadmap/stage/stage_submit.py`

## 3. Documents

- [x] 3.1 Update `docs/CLUSTER.md`, `k8s/README.md`, and generated command reference docs
  - Verification: `$ uv run devops docs check`
