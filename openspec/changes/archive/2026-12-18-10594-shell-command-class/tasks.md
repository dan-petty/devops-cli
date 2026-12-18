# Tasks

## 1. Record the command class

Kind: behavior. Reads: `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/telemetry/instruments.py`. Changes: `tests/roadmap/test_roadmap_tool_error_classes.py`, `tests/telemetry/test_telemetry_instruments.py`, `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/telemetry/instruments.py`.

- [x] 1.1 Write the failing tests first: `pytest -x tests/secret_path` gives the class `pytest` and `exit_nonzero` with no argument text, an unknown command gives `other`, and the span attribute is set.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_tool_error_classes.py tests/telemetry/test_telemetry_instruments.py`
- [x] 1.2 Add `command_class`, the counter and the span attribute.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_tool_error_classes.py tests/telemetry/test_telemetry_instruments.py`

## 2. Document the counter

Kind: documents. Reads: `docs/TELEMETRY.md`. Changes: `docs/TELEMETRY.md`.

- [x] 2.1 Add the counter to `docs/TELEMETRY.md`.
  - Verification: `$ uv run devops docs check`
