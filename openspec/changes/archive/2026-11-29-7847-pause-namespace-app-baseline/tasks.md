# Tasks

## 1. Behavior

- [x] 1.1 Write failing test for pausing the namespace-tracking Argo CD Application under `--allow-baseline`
  - Verification: `$ uv run pytest -q tests/k8s/test_k8s_volume_move.py`
- [x] 1.2 Include the namespace-tracking Argo CD Application in `_pause_order` when `baseline_window` is active
  - Verification: `$ uv run pytest -q tests/k8s/test_k8s_volume_move.py`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
