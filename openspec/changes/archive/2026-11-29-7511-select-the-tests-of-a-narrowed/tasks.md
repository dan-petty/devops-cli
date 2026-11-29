# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/commands/test_test_selection.py` for `--testmon` on source-path runs, `--testmon-noselect` on trigger and fallback full runs, no testmon flags on direct test targets and `--repeat` runs, `.testmondata` in `.gitignore`, and `pytest-testmon` options in `pytest --help`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest tests/commands/test_test_selection.py -q`
- [x] 1.2 Add `.testmondata` to `.gitignore` and update `devops ci test` target resolution and command builder in `src/devops_cli/commands/ci.py` to pass `--testmon` / `--testmon-noselect` appropriately
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest tests/commands/test_test_selection.py tests/commands/test_ci.py tests/commands/test_ci_repeat.py -q`

## 2. Documents & Checks

- [x] 2.1 Verify `git check-ignore -q .testmondata`, `uv sync --locked`, `uv run pytest --help`, and `devops ci --only lint,format,typecheck,security,docs,test-tree`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml devops ci --only lint,format,typecheck,security,docs,test-tree`
