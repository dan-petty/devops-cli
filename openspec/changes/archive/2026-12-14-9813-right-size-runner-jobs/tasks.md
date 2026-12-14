# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for the ladder, the row of each job type and the policy rule
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_size.py tests/k8s/test_roadmap_service_jobs_policy_size.py`
- [x] 1.2 Add the rows and `runner_size`, map each unit builder to its row, and change the policy
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_size.py tests/k8s/test_roadmap_service_jobs_policy_size.py tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_fix_conflict.py`
- [x] 1.3 Check the changed policy on the API server
  - Verification: `$ kubectl apply --dry-run=server -f k8s/devops/roadmap-service/admissionpolicy.yaml`

## 2. Documents

- [x] 2.1 Correct `docs/CLUSTER.md`, `docs/guidelines/kubernetes.md`, the comments and the specs
  - Verification: `$ uv run devops docs check`
