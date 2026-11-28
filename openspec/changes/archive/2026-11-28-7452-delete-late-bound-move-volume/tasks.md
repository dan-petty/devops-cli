# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/k8s/test_k8s_volume_move.py` for immediate and polled late-bound PV reclaim-policy patching during `<claim>-move` undo.
  - Kind: behavior.
  - Verification: `$ uv run devops ci test tests/k8s/test_k8s_volume_move.py`
- [x] 1.2 Update `_discard_move_claim` in `src/devops_cli/k8s/volume_move.py` and add bounded wait defaults in `src/devops_cli/config/defaults.py`.
  - Kind: behavior.
  - Verification: `$ uv run devops ci test tests/k8s/test_k8s_volume_move.py`

## 2. Documents

- [x] 2.1 Update `local-path-volume-placement` capability spec delta and verify OpenSpec checks pass.
  - Kind: other.
  - Verification: `$ uv run devops openspec check`

Pending a person: after merge, test an immediately failing live move to `longhorn` and confirm `kubectl get pv -o json` holds no `Released` `<claim>-move` volume; review the diff in tuicr (`tuicr -r origin/main..HEAD`).
