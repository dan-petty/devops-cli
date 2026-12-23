# Tasks

## 1. Behavior

- [x] 1.1 Add failing ACL tests for `sweep` on all six state key kinds and `+rename`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_state_stores.py tests/k8s/test_cluster_secrets.py`
- [x] 1.2 Grant `sweep` the six key patterns and `+rename`, re-record ACL fixture against `valkey:9.2.2-alpine`, and update `tests/k8s/test_cluster_secret_plan.py`
  - Verification: `$ uv run pytest -n 0 tests/valkey/test_roadmap_state_acl_contract.py tests/k8s/test_cluster_secrets.py tests/k8s/test_cluster_secret_plan.py tests/roadmap/test_roadmap_state_stores.py tests/roadmap/stores/test_item_read_model.py tests/roadmap/test_roadmap_sweep.py`

## 2. Documents

- [x] 2.1 Update the `sweep` row in `docs/CLUSTER.md` and the comment above `ROADMAP_STATE_VALKEY_ACL_TEMPLATE`
  - Verification: `$ uv run devops docs check`
