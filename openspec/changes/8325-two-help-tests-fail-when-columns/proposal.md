# Proposal

## Why

The two help tests read the width of the shell that runs them (#8325). `tests/conftest.py` sets `typer.rich_utils.FORCE_TERMINAL = None`, and `None` leaves Rich's own `FORCE_COLOR` check in charge. A shell that forces a terminal then reaches the help panel, and with `TERM=dumb` the panel reports 80x25 and ignores `COLUMNS`; the metrics help test then reads a broken `Prometheus metrics scraping`.

## What Changes

- `tests/conftest.py` sets `typer.rich_utils.FORCE_TERMINAL` to `False`, at import and in `reset_dry_run_state`, so Typer's help console never forces a terminal and reads `COLUMNS`.
- A new guard module `tests/commands/test_help_width.py` fails when a help text depends on the shell.
- `tests/output/test_output.py` reads the new value and covers a forced terminal.

## Capabilities

This change adds no capability and modifies none. It changes test support and tests, and no consumer observes a behavior.

## Impact

- `tests/conftest.py`: the two assignments of `FORCE_TERMINAL` and their comment.
- `tests/commands/test_help_width.py`: new guard tests for `infra --help` and `sandbox metrics --help`.
- `tests/output/test_output.py`: the #1041 test reads the new value and a forced terminal.
- No product code changes: the CLI keeps reading the terminal of the person.

## Feasibility

- The probe line "The path `tests/conftest.py` is a file of the staging commit." holds, and so does "The path `tests/commands/test_sandbox_metrics.py` is a file of the staging commit.".
- The issue's trigger does not hold in this clone: `COLUMNS=0 uv run pytest -n 0` on the two tests printed `2 passed`, so the shell's `COLUMNS=0` alone fails neither test.
- The dependence on the shell is real with a forced terminal: `COLUMNS=0 FORCE_COLOR=1 uv run pytest -n 0` on the same two tests printed `1 failed, 1 passed`, and the metrics help panel was 80 columns wide.
- A probe of the help console through the `cli` fixture printed `none sandbox False 80` for the current `None` and `force_false sandbox True 250` for `False`: the current panel is 80 wide and the change gives 250.
- The cause is in the test support: `tests/conftest.py` sets `FORCE_TERMINAL` to `None`, and Rich reads `FORCE_COLOR` for itself, so a shell that forces a terminal reaches the help panel.
- The help panel is Typer's: `src/devops_cli/core/cli.py` renders it with `rich_format_help`, so the product console in `src/devops_cli/output` is not the cause.
- The plan adds no code for `COLUMNS=0`, which needs none. It removes the dependence on a forced terminal.
- The first check of the implementation is `uv run devops ci test tests/commands/test_help_width.py`: it fails on the base and passes after the change.
- The second check is `uv run devops ci test tests/output/test_output.py`: it passes on the base, and the group updates the #1041 test to the new value and passes.

## Existing Tool Considered

Rich (https://pypi.org/project/rich), MIT, last activity 2026-04-12, maintained, is the console library the CLI already uses. The change sets its `FORCE_TERMINAL` constant in the test support and builds no code of its own, so the cost is 0 tokens and no elapsed time. The change deletes no internal code.
