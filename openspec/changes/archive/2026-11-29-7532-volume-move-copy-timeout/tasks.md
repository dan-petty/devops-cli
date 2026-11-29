# Tasks

## 1. Behavior

- [x] 1.1 Add `k8s.volume_move_copy_timeout_seconds` with positive bound and `DEFAULT_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS` default, and wire it into `pv-migrate` copy
  - Verification: `$ uv run --no-sync pytest -n 0 tests/k8s/test_k8s_volume_move.py`

## 2. Documents

- [x] 2.1 Reference `k8s.volume_move_copy_timeout_seconds` in `devops k8s volume move` help and check docs
  - Verification: `$ uv run devops ci docs`
