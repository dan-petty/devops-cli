# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for renamed `cloudflare` command tree, `-f`/`--force`, removed old paths exiting 2, and `tests/commands/test_api_command_names.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/commands/test_api_command_names.py tests/commands/test_cloudflare_dry_run.py tests/commands/test_cloudflare_commands.py -q`
- [x] 1.2 Rename `cloudflare` commands, option short flags, references (`settings.py`, `gitea.py`, `docs/CLUSTER.md`), and update `test_cli_format_adoption.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/commands/test_api_command_names.py tests/commands/test_cloudflare_dry_run.py tests/commands/test_cloudflare_commands.py tests/commands/test_cli_format_adoption.py tests/commands/test_environment_root_commands.py -q`

## 2. Documents

- [x] 2.1 Regenerate CLI/ENV docs and verify `docs check`, `openspec check`, and `ruff`/`mypy`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check && UV_COMPILE_BYTECODE=0 uv run devops openspec check`
