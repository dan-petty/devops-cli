# Tasks

## 1. Behavior

- [x] 1.1 Set the sizes of the templates, the table `RUNNER_SIZES` (16Gi) and the admission policy
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_size.py tests/k8s`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md` and the specs
  - Verification: `$ uv run devops docs check`
