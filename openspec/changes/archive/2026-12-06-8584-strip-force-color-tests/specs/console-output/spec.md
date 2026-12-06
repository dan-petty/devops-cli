## ADDED Requirements

### Requirement: Test sessions unset shell FORCE_COLOR before creating Rich consoles
The pytest configuration SHALL unset `FORCE_COLOR` via `pytest-env` before test collection and Rich console creation so `Console(file=io.StringIO()).is_terminal` stays `False`.

#### Scenario: Pytest runs with shell FORCE_COLOR and GITHUB_ACTIONS set
- **WHEN** `FORCE_COLOR=1 GITHUB_ACTIONS=true uv run pytest -n 0 tests/output/test_output.py::test_a_console_does_not_read_force_color_from_the_shell -q` executes
- **THEN** `FORCE_COLOR` is absent from the test environment and `Console(file=io.StringIO()).is_terminal` is `False`
