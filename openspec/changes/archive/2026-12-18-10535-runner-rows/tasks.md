# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests: each job type gets its row, the policy admits the new row and no other size
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_size.py tests/k8s/test_roadmap_service_jobs_policy_size.py -q`
- [x] 1.2 Add the rows to `RUNNER_SIZES` and to the size rule of the policy
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_size.py tests/k8s/test_roadmap_service_jobs_policy_size.py tests/k8s/test_roadmap_service_jobs_policy_component.py -q`

## 2. Documents

- [x] 2.1 Fix `docs/CLUSTER.md` and the spec of the row of each job type
  - Verification: `$ uv run devops docs check`
