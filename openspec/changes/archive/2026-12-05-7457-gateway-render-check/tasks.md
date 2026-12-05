# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for `--check` (stale diff exits 1, current exits 0, `--check --apply` exits 2, `--help` lists `--check`) in `tests/commands/test_ai_model_gateway_dry_run.py`
  - Kind: behavior.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_ai_model_gateway_dry_run.py`
- [x] 1.2 Implement `--check` and `--check`/`--apply` mutual exclusion in `src/devops_cli/commands/ai_gateway.py`
  - Kind: behavior.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_ai_model_gateway_dry_run.py tests/ai/test_ai_gateway_render.py`

## 2. Documents

- [x] 2.1 Regenerate CLI reference (`docs/commands/ai.md`) and verify `--check` documentation and `devops docs check`
  - Kind: other.
  - Verification: `$ uv run devops docs generate && uv run devops docs check && uv run pytest -n 0 tests/commands/test_ai_model_gateway_dry_run.py`
