# Tasks

## 1. Behavior

- [x] 1.1 Write failing RBAC coverage test in `tests/infra/test_nodes.py`
  - Verification: `$ uv run pytest -n 0 tests/infra/test_nodes.py -k infra_apply_rbac`
- [x] 1.2 Add `node.k8s.io/runtimeclasses` (`get`, `list`) to `k8s/devops/infra-apply-rbac.yaml`
  - Verification: `$ uv run pytest -n 0 tests/infra/test_nodes.py`
