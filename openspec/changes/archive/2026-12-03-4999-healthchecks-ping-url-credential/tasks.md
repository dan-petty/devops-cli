# Tasks

## 1. Behavior

- [x] 1.1 Write `tests/k8s/test_cluster_secret_healthchecks.py` for the credential declaration
  - Verification: `$ uv run devops ci test tests/k8s/test_cluster_secret_healthchecks.py` passes
- [x] 1.2 Add `healthchecks.ping_url` to `CREDENTIALS`, the keyring entry to `tests/security/test_config_declarations.py`
  - Verification: `$ uv run devops ci test tests/security/test_config_declarations.py` passes

## 2. Documents

- [x] 2.1 Regenerate `docs/ENV_VARS.md`
  - Verification: `$ uv run devops docs generate` leaves no further change
