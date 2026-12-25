# Tasks

## 1. The templates (kubernetes)

- [x] 1.1 Write the failing test of the rule, then add the `podSpecPatch` to `roadmap-alternatives` and `roadmap-resolve`
  - Verification: `$ uv run pytest -q -n 0 tests/k8s/test_argo_volume_read_only.py`

## 2. The init-less layout (python)

- [x] 2.1 Leave the container `supervisor` out of the log and of the end of a unit
  - Verification: `$ uv run pytest -q -n 0 tests/k8s/test_k8s_cluster_job_api.py`
- [x] 2.2 Read the container `supervisor` in the two runner facts
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/project_review/test_review_catalog.py`

## 3. Documents (docs)

- [x] 3.1 Name the container of each layout in `docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`
