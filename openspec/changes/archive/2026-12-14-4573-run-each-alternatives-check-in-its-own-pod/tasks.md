# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit tests for WorkflowTemplate, NetworkPolicy, alternatives submitter, `--job-item` selection, shallow clone inventory, brain digest order, shared request windows, and `ServiceRow.ALTERNATIVES` token permissions
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_alternatives_pod.py`
- [x] 1.2 Add `k8s/devops/workflowtemplate-roadmap-alternatives.yaml`, register it in `k8s/devops/kustomization.yaml`, and add `searxng-alternatives-clients` in `k8s/devops/networkpolicy-research.yaml`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files`
- [x] 1.3 Add `roadmap.alternatives.github_token_file`, `devops gh app-token --row/--repo`, Workflow builders in `cluster_job.py`, `alternatives_submit.py`, `_run_alternatives_adapter` Workflow submission, and `devops roadmap alternatives --job-item`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_alternatives_pod.py tests/roadmap/test_roadmap_alternatives_item_writes.py tests/roadmap/test_roadmap_alternatives_item_trace.py tests/roadmap/test_roadmap_alternatives_urgent.py tests/k8s/test_devops_jobs_llm_key.py`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md`, `docs/roadmap/alternatives.md`, and generated command/config docs, and run repo checks
  - Verification: `$ uv run devops docs generate && uv run devops docs check && uv run openspec validate --strict 4573-run-each-alternatives-check-in-its-own-pod`
