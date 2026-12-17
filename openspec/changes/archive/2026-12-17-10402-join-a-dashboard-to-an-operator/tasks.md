# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests first. A table with `catalog_service` joins that service, and each wrong use of the field exits 1.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_catalog.py` (fails before 1.2)
- [x] 1.2 Implement the behavior.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_catalog.py`

## 2. Documents

- [x] 2.1 Name the field in `k8s/README.md`.
  - Verification: `$ uv run devops docs check`
