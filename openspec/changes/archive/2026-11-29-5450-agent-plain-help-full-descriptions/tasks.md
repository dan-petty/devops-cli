# Tasks

## 1. Tests (TDD First)

- [x] 1.1 Add failing tests in `tests/core/test_plain_help.py` covering agent plain group help without `...` truncation, person Rich help, user `TYPER_USE_RICH=1` override, `entry.main` env default, `devops_cli_help_requests_total` metric emission, and plain error hint parsing
  - Verification: `$ .venv/bin/pytest -q tests/core/test_plain_help.py tests/core/test_usage_hints.py`

## 2. Implementation

- [x] 2.1 Set `TYPER_USE_RICH=0` for agent callers in `src/devops_cli/entry.py`, add `_use_rich_help`, `format_help` / `format_commands` full first-paragraph formatting, and help request counting in `src/devops_cli/core/cli.py`, add `HELP_REQUESTS_TOTAL` in `src/devops_cli/telemetry/instruments.py`, expose `usage_caller` / `record_help_request` in `src/devops_cli/telemetry/usage_errors.py`, and handle plain Click error text in `tests/core/test_usage_hints.py`
  - Verification: `$ .venv/bin/pytest -q tests/core/test_plain_help.py tests/core/test_usage_hints.py tests/telemetry/test_usage_errors.py tests/roadmap/test_roadmap_command_help.py`

## 3. Docs & Quality Gates

- [x] 3.1 Document `devops_cli_help_requests_total` in `src/devops_cli/docs/generator.py`, regenerate docs (`devops docs generate`), archive OpenSpec change `5450-agent-plain-help-full-descriptions`, and run `devops ci` checks
  - Verification: `$ DEVOPS_CLI_CONFIG=config.example.yaml uv run devops docs generate && DEVOPS_CLI_CONFIG=config.example.yaml uv run devops openspec archive 5450-agent-plain-help-full-descriptions && DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,openspec,test-tree`
