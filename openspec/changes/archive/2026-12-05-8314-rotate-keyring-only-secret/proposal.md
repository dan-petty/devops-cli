# Proposal: #8314

## Why

`devops config set <key> --generate --rotate` previously accepted only keys backed by a Settings field (`is_config_key(key)`), rejecting keyring-only generated rows of the cluster Secret table (`grafana_renderer_token`, `searxng_secret_key`, and `searxng_metrics_password`) with `Unknown config key: '<key>'`. Under the owner decision of 2026-12-03, agents rotate credentials whose values no agent sees.

## What Changes

- Add `generator_for_keyring_key` and `generator_keyring_keys` in `src/devops_cli/k8s/cluster_secrets.py` to look up `SecretGenerator` entries for keyring-only rows (`source.option is None`).
- Extend `devops config set` and `_store_generated` in `src/devops_cli/commands/config.py` so `--generate` (and `--generate --rotate`) accepts keyring keys of Secret table rows declaring a generator, writes directly to that keyring entry without touching any config file or printing any value character, and honors `--dry-run`.
- Keep `Unknown config key: '<key>'` for keys matching neither a config setting nor a generated keyring-only row.
- Update `HELP.config` / command help text if needed and regenerate CLI docs (`uv run devops docs generate`).

## Capabilities

- `config-commands`: modified with keyring-only generated/rotated key behavior on `devops config set`.

## Impact

- Commands: `devops config set <keyring_key> --generate [--rotate] [--dry-run]`, `docs/CLI_REFERENCE.md`, `docs/commands/config.md`.

## Feasibility

- Reproduced on `main`: `uv run devops config set grafana_renderer_token --generate --rotate --dry-run` exits 1 with `Unknown config key: 'grafana_renderer_token'`.
- Verified `cluster_secrets.py` already exposes `keyring_only_keys`, `generator_for_option`, and `CLUSTER_SECRETS` / `load_cluster_secrets_table()`.

## Existing Tool Considered

The alternatives check of 2026-12-04 records verdict `none` (`Tool: none found`): External Secrets Operator and Sealed Secrets sync or seal existing Secrets rather than generating values into the project keyring table for `devops config set`. Extending the existing `cluster_secrets` loader and `commands/config.py` keeps one Secret table and one set of output rules.
