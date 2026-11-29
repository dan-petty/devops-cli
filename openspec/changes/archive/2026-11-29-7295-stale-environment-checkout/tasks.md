# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit and CLI tests in `tests/k8s/test_environment.py` covering checkout/branch fields, stale/dirty/bare warnings and write refusals, offline `local_read=True`, and all writing commands vs dry-run
  - Verification: `$ uv run pytest tests/k8s/test_environment.py`
- [x] 1.2 Add checkout freshness messages under `ERRORS.k8s`, implement local git checks in `resolve_environment`, propagate `write` in `load_cluster_secrets_table`, and wire `write=` in writing commands
  - Verification: `$ uv run pytest tests/k8s/test_environment.py`

## 2. Documents

- [x] 2.1 Update OpenSpec specs and verify docs and CI quality gates
  - Verification: `$ uv run devops openspec check && uv run devops ci --check --no-cache --skip test,outdated`
