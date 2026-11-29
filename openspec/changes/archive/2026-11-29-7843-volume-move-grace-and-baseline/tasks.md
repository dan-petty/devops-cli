# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for grace-period stop wait and `--allow-baseline` orchestration
  - Verification: `$ uv run pytest -q tests/k8s/test_k8s_volume_move.py`
- [x] 1.2 Implement grace-period stop wait and `--allow-baseline` PSA window in volume move
  - Verification: `$ uv run pytest -q tests/k8s/test_k8s_volume_move.py tests/commands/k8s/ tests/security/test_config_declarations.py`

## 2. Documents

- [x] 2.1 Regenerate CLI reference documentation and verify OpenSpec and CI checks
  - Verification: `$ uv run devops docs generate`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
