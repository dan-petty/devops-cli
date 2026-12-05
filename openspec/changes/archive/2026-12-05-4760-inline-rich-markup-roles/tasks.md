# Tasks

## 1. Behavior

- [x] 1.1 Add `.ast-grep/rules/rich-raw-color-markup.yml` and `.ast-grep/rule-tests/rich-raw-color-markup-test.yml` rejecting raw Rich colors and `dim` outside `src/devops_cli/output/console.py`.
  - Kind: behavior.
  - Verification: `$ unset VIRTUAL_ENV && uv run ast-grep test --skip-snapshot-tests`
- [x] 1.2 Migrate inline Rich markup tags, raw style keyword arguments, defaults, and direct `Console()` instances across `src/devops_cli` to theme roles and `get_console`/`ensure_output_theme`, and update returned-markup test expectations.
  - Kind: behavior.
  - Verification: `$ unset VIRTUAL_ENV && uv run ast-grep scan src/devops_cli && uv run pytest tests/output tests/commands/test_sandbox_logs.py tests/commands/test_sandbox_metrics.py tests/review/test_report.py`

## 2. Documents

- [x] 2.1 Verify `openspec validate`, `devops docs check`, and `make lint`.
  - Kind: documents.
  - Verification: `$ unset VIRTUAL_ENV && make lint`
