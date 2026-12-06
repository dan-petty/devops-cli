# Proposal: #8584

## Why
When an outer shell sets `FORCE_COLOR=1` and `GITHUB_ACTIONS=true`, Rich sees `FORCE_COLOR` during pytest runs under `TERM=dumb`, treats the console as an 80x25 dumb terminal (`Console.is_terminal == True`), and wraps output tables at 80 columns, causing many tests in `tests/output` and `tests/commands` to fail.

## What Changes
- Add `pytest-env==1.9.0` to the `dev` dependency group in `pyproject.toml` and `uv.lock`.
- Configure `env = ["U:FORCE_COLOR"]` under `[tool.pytest.ini_options]` so pytest unsets `FORCE_COLOR` before test collection or Rich console construction.
- Add `test_a_console_does_not_read_force_color_from_the_shell` to `tests/output/test_output.py` asserting that `Console(file=io.StringIO()).is_terminal` is `False` even when invoked with `FORCE_COLOR=1 GITHUB_ACTIONS=true`.

## Capabilities
- `console-output`: Unset `FORCE_COLOR` for the pytest session via `pytest-env` and guard `Console(file=io.StringIO()).is_terminal` against shell `FORCE_COLOR`.

## Impact
- `pyproject.toml`
- `uv.lock`
- `tests/output/test_output.py`

## Feasibility
Confirmed against `pyproject.toml`, `pytest_env` (`U:FORCE_COLOR` unset flag), and `FORCE_COLOR=1 GITHUB_ACTIONS=true uv run pytest tests/output tests/commands -n4` on `origin/main` (`78bb16ddd`).

## Existing Tool Considered
Used `pytest-env` (partial coverage from the alternatives check) configured with `U:FORCE_COLOR` in `pyproject.toml`, plus a dedicated guard test in `tests/output/test_output.py` for the part `pytest-env` alone does not verify.
