# Design

## Decisions

- **Lookup in `cluster_secrets.py`**: Add `generator_for_keyring_key(keyring_key, table=...)` matching `source.key == keyring_key` where `source.option is None` and `entry.generator is not None`.
- **Fallback semantics in `commands/config.py`**:
  - If `is_config_key(key)` is true, preserve existing lookup (`CLUSTER_SECRETS`, then `load_cluster_secrets_table()`, so environment-backed Settings keys still raise missing-tree `ConfigurationError` naming `infra.repos` when unconfigured).
  - When `generate` is true and `is_config_key(key)` is false, check `CLUSTER_SECRETS` first for a matching keyring-only generator (`keyring_name = key`), then `load_cluster_secrets_table()` (translating missing-tree `ConfigurationError` or `None` into `_unknown_key(key)` so unknown keys always report `Unknown config key: '<key>'` with or without an environment tree).
  - Non-generate calls (`devops config set <key> <value>` or `--from-file`) continue rejecting non-settings keys via `_unknown_key(key)` immediately.

## Rejected alternatives

- **Hard-coding keyring key names (`grafana_renderer_token`, `searxng_secret_key`, `searxng_metrics_password`) in `config.py`**: Rejected because rows belong solely to the Secret table loader (`cluster_secrets.py`).
- **Adding `--rotate` generation to `devops k8s push-secrets`**: Rejected because keyring generation must work without cluster connectivity or push side effects.
