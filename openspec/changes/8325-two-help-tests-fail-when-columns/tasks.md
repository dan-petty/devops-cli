# Tasks

## 1. Write the guard tests for the help width

Kind: other. Reads: `tests/commands/test_infra_node.py`, `tests/commands/test_sandbox_metrics.py`. Changes: `tests/commands/test_help_width.py` (new).

New lines: `tests/commands/test_help_width.py` 50

- [ ] 1.1 Add `test_help_keeps_its_phrases_under_a_forced_terminal`, `test_node_help_keeps_its_row_under_a_forced_terminal` and `test_two_shell_widths_give_one_help_text` to `tests/commands/test_help_width.py`, with the phrases of `tests/commands/test_sandbox_metrics.py` and the node row of `tests/commands/test_infra_node.py`, and with `FORCE_COLOR` set to `1` and `COLUMNS` set to `0` in the process environment.
  - Verification: `$ uv run devops ci test tests/commands/test_help_width.py` fails on the base

## 2. Stop the test support forcing a terminal

Kind: other. Reads: `tests/conftest.py`, `tests/output/test_output.py`. Changes: `tests/conftest.py`, `tests/output/test_output.py`.

- [ ] 2.1 Set `typer.rich_utils.FORCE_TERMINAL` to `False` in `tests/conftest.py`, at import and in `reset_dry_run_state`, and say in the comment why `None` lets Rich force an 80-column dumb terminal; change `test_cli_help_panel_renders_at_conftest_width_under_github_actions` in `tests/output/test_output.py` to `test_cli_help_panel_renders_at_conftest_width_under_a_forced_terminal`, which sets `FORCE_COLOR` and expects `FORCE_TERMINAL is False` and a 250-column panel.
  - Verification: `$ uv run devops ci test tests/commands/test_help_width.py tests/output/test_output.py` passes

## Criteria

- Group 2: With `COLUMNS=0` in the shell, both tests pass with `uv run pytest -n 0`.
- Group 1: A test fails if a help test depends on the width of the shell.
