# Design

## Decisions
- Add `pytest-env==1.9.0` to the `dev` group and configure `[tool.pytest.ini_options]` with `env = ["U:FORCE_COLOR"]`. In `pytest-env`, `U:` unsets the variable if present (`os.environ.pop`), whereas `D:` sets a default only when absent; unsetting `FORCE_COLOR` before collection prevents Rich `Console` instances from entering 80x25 dumb-terminal mode.
- Add `test_a_console_does_not_read_force_color_from_the_shell` in `tests/output/test_output.py` checking `Console(file=io.StringIO()).is_terminal is False` so any future removal or misconfiguration fails immediately when run under `FORCE_COLOR=1`.

## Rejected alternatives
- Using an autouse fixture in `tests/conftest.py`: runs after module-level imports during collection and duplicates configuration that `pytest-env` handles cleanly in `pyproject.toml`.
- Using `D:FORCE_COLOR`: in `pytest-env`, `D:` skips variables that are already set in the environment and leaves `FORCE_COLOR=1` intact.
