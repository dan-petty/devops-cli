# Tasks

## 1. Settings and `devops roadmap review due`

- [x] 1.1 Write failing unit tests in `tests/roadmap/project_review/test_review_due.py` for due week selection cap, deleted week re-selection, current week exclusion, 30-day vs oldest-index scan bound, `--run` cap of 3 with timeout and `--publish --replace`, `--window A..B` routing, `--dry-run`, settings defaults/ceilings, and manifest contracts.
- [x] 1.2 Add `roadmap.project_review.due_limit` (default 3) and `roadmap.project_review.review_timeout_seconds` (default 480) to `defaults.py`, `constants.py`, and `settings.py`.
- [x] 1.3 Implement `src/devops_cli/roadmap/project_review/due.py` and register `devops roadmap review due` in `src/devops_cli/commands/roadmap_review.py`.

## 2. Argo Workflows manifests, NetworkPolicy, and docs

- [x] 2.1 Add `k8s/devops/workflowtemplate-project-review.yaml`, `k8s/devops/cronworkflow-project-review.yaml`, and `k8s/devops/networkpolicy-project-review.yaml`, list them in `k8s/devops/kustomization.yaml`, and add `workflowtemplate-project-review.yaml` to `tests/k8s/test_devops_jobs_llm_key.py`.
- [x] 2.2 Update `docs/roadmap/jobs.md` and `docs/CLUSTER.md`, regenerate docs (`uv run devops docs generate`), and verify `argo-lint`, `kube-linter`, `kubeconform`, `rumdl-check`, `docs-check`, `ruff`, `mypy --strict`, and `pytest`.
