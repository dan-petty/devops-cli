# Tasks

## 1. Behavior

- [x] 1.1 Write `tests/k8s/test_cluster_secret_healthchecks.py` for the credential, the row and the skip
  - Verification: `$ uv run devops ci test tests/k8s/test_cluster_secret_healthchecks.py` passes
- [x] 1.2 Add `healthchecks.ping_url` to `CREDENTIALS`, the keyring entry to `tests/security/test_config_declarations.py`, and the row to `tests/fixtures/cluster-secrets.toml`
  - Verification: `$ uv run devops ci test tests/security/test_config_declarations.py tests/k8s/test_cluster_secrets_file.py` passes

## 2. Documents

- [x] 2.1 Regenerate `docs/ENV_VARS.md`
  - Verification: `$ uv run devops docs generate` leaves no further change
