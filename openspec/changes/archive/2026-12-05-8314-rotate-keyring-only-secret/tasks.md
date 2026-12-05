# Tasks

## 1. Keyring-only generate and rotate (Tests first)

- [x] 1.1 Write failing tests in `tests/commands/test_config_commands.py` covering first store (`--generate`), rotation (`--generate --rotate`), zero secret leakage in output, `--dry-run`, and `Unknown config key` error on `no_such_key`.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/commands/test_config_commands.py`
- [x] 1.2 Add `generator_for_keyring_key` in `src/devops_cli/k8s/cluster_secrets.py` and extend `_store_generated` / `set_value` in `src/devops_cli/commands/config.py`.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/commands/test_config_commands.py`

## 2. Documents and quality gates

- [x] 2.1 Update `HELP.config` / command help text as needed and run `uv run devops docs generate` and `uv run devops docs check`.
  - Verification: `$ unset VIRTUAL_ENV && uv run devops docs check`
- [x] 2.2 Run `ruff check`, `mypy`, `tests/invariants/test_living_specs.py`, and `openspec validate 8314-rotate-keyring-only-secret --strict`.
  - Verification: `$ unset VIRTUAL_ENV && uv run ruff check src/ tests/ && uv run mypy src/devops_cli/commands/config.py src/devops_cli/k8s/cluster_secrets.py`
