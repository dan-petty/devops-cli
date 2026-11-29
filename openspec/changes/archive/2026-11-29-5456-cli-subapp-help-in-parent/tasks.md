# Tasks

## 1. Behavior

- [x] 1.1 Add failing unit and full-tree tests in `tests/core/test_cli_group_help.py` verifying sub-app help propagation, explicit override precedence, and non-empty help across all visible groups and commands
  - Verification: `$ uv run pytest tests/core/test_cli_group_help.py`
- [x] 1.2 Fix `OTelTyper.add_typer` in `src/devops_cli/core/cli.py` and document `ssh.register` in `src/devops_cli/commands/ssh.py`
  - Verification: `$ uv run pytest tests/core/test_cli_group_help.py`

## 2. Documents

- [x] 2.1 Regenerate CLI reference docs and run CI checks plus `fail-to-pass`
  - Verification: `$ uv run devops docs generate && uv run devops ci fail-to-pass --base origin/main && uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree`
