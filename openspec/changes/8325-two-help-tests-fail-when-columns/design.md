# Design

## Decisions

- **Set `TYPER_USE_RICH=1` in the `_TERMINAL_ENV` of `tests/conftest.py`**: `_use_rich_help` returns the `TYPER_USE_RICH` value when it is set, so the help mode of a test no longer depends on `is_agent_caller`. Rich help reads `COLUMNS` (250), and each phrase stays whole. The tests of plain help (`tests/core/test_plain_help.py`, `tests/core/test_usage_hints.py`) call `monkeypatch.delenv("TYPER_USE_RICH")` and keep their meaning. The `cli` fixture in `tests/support/cli.py` stays as it is, because its runner env would override that `delenv`.
- **Set `typer.rich_utils.FORCE_TERMINAL` to `False` in the test support**: `None` lets Rich's own `FORCE_COLOR` check decide that the console is a terminal, and with `TERM=dumb` the console then reports 80x25 and ignores `COLUMNS`. `False` makes the help console read `COLUMNS`.
- **Keep the product code as it is**: `_use_rich_help` and the agent check stay. An agent still gets plain help outside the tests, and the product console in `src/devops_cli/output` keeps reading the terminal of the person.
- **Guard the help text against the caller and the shell**: the new tests in `tests/commands/test_help_width.py` use the `agent_caller` fixture, set `FORCE_COLOR` to `1`, and read the help through the `cli` fixture. They fail on the base, where an agent caller gets plain help, and they fail if a later test-support change brings the caller or the shell back into the help text. One test reads `sandbox metrics --help` for a person caller and for an agent caller and compares the two texts.

## Rejected alternatives

- **Set only `FORCE_TERMINAL` to `False`**: this does not change plain Click help, so the two tests still fail in an agent shell. It fixes only the `FORCE_COLOR` dependence.
- **Remove the agent markers in `tests/conftest.py`**: this hides the caller from every test, and many tests set the markers on purpose through `agent_caller`. `TYPER_USE_RICH` is the existing switch for the help mode.
- **Add `TYPER_USE_RICH` to the runner env in `tests/support/cli.py`**: the env of the runner would override `monkeypatch.delenv("TYPER_USE_RICH")` in the plain-help tests, and they would fail.
- **Set `typer.rich_utils.MAX_WIDTH` to 250**: Rich's `Console.size` returns 80x25 for a dumb terminal before it reads a width that has no height, so the metrics phrase still breaks under a forced terminal, and plain Click help ignores `MAX_WIDTH`.
- **Change the asserted phrases to short words**: the issue forbids it, because it hides the wrap.
