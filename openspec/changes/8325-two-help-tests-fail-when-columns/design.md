# Design

## Decisions

- **Set `typer.rich_utils.FORCE_TERMINAL` to `False` in the test support**: `None` lets Rich's own `FORCE_COLOR` check decide that the console is a terminal, and with `TERM=dumb` the console then reports 80x25 and ignores `COLUMNS`. `False` makes `is_terminal` false, so the help console reads `COLUMNS` (250) and prints each phrase whole. The probe printed `force_false sandbox True 250` where the current `None` printed `none sandbox False 80`.
- **Keep the product console reading the terminal**: the two help panels are Typer's, and `src/devops_cli/core/cli.py` renders them with `rich_format_help`. The console that `get_console` builds in `src/devops_cli/output/console.py` keeps reading the terminal of the person.
- **Guard both help texts with a forced terminal**: the new tests in `tests/commands/test_help_width.py` set `FORCE_COLOR` to `1` and `COLUMNS` to `0` in the process environment and read the help through the `cli` fixture, so a later test-support change that brings the shell width back fails them; one test reads `sandbox metrics --help` at two shell widths and compares the two texts.

## Rejected alternatives

- **Set `typer.rich_utils.MAX_WIDTH` to 250**: Rich's `Console.size` returns 80x25 for a dumb terminal before it reads a width that has no height, and the probe printed "max_width_250 sandbox False 80": the metrics phrase still breaks.
- **Replace `TERM=dumb` with a real terminal type in `_TERMINAL_ENV`**: the dumb terminal is what stops Rich from writing control codes, and the `_TERMINAL_ENV` dict at `tests/support/cli.py` and `tests/conftest.py` feeds every test console, so the change would reach the progress bars and tables of the whole suite.
- **Pin a width in `src/devops_cli/output`**: the help panels come from `src/devops_cli/core/cli.py` and its `rich_format_help` call, not from the product console, so a width there changes no help text, and the CLI would stop reading the terminal of a person.
