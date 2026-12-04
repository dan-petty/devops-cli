# Tasks

## 1. Write the guard tests for the help text

Kind: other. Reads: `tests/commands/test_infra_node.py`, `tests/commands/test_sandbox_metrics.py`, `tests/support/agent_markers.py`. Changes: `tests/commands/test_help_width.py` (new).

New lines: `tests/commands/test_help_width.py` 60

- [x] 1.1 Add `test_help_keeps_its_phrases_for_an_agent_caller`, `test_node_help_keeps_its_row_for_an_agent_caller` and `test_help_is_the_same_for_a_person_and_an_agent` to `tests/commands/test_help_width.py`, with the phrases of `tests/commands/test_sandbox_metrics.py` and the node row of `tests/commands/test_infra_node.py`. Each test uses the `agent_caller` fixture (the last test also reads the person case with `person_caller`) and sets `FORCE_COLOR` to `1` with `monkeypatch`.
  - Verification: `$ uv run devops ci test tests/commands/test_help_width.py` fails on the base

## 2. Pin the help mode and the terminal in the test support

Kind: other. Reads: `tests/conftest.py`, `tests/output/test_output.py`, `src/devops_cli/core/cli.py`. Changes: `tests/conftest.py`, `tests/output/test_output.py`.

- [x] 2.1 Add `TYPER_USE_RICH` with the value `1` to `_TERMINAL_ENV` in `tests/conftest.py`, and set `typer.rich_utils.FORCE_TERMINAL` to `False` at import and in `reset_dry_run_state`. Say in the comment that an agent caller gets plain Click help at 80 columns and that `None` lets Rich force an 80-column dumb terminal. In `tests/output/test_output.py`, change `test_cli_help_panel_renders_at_conftest_width_under_github_actions` to expect `FORCE_TERMINAL is False`.
  - Verification: `$ uv run devops ci test tests/commands/test_help_width.py tests/output/test_output.py tests/core/test_plain_help.py tests/core/test_usage_hints.py` passes

## Criteria

- Group 2: With `COLUMNS=0` in the shell, both tests pass with `uv run pytest -n 0`.
- Group 1: A test fails if a help test depends on the width of the shell.
