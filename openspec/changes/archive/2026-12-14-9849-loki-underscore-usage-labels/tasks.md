# Tasks

## 1. Behavior

- [x] 1.1 Add failing test `test_loki_otlp_underscore_stream_labels_are_parsed` in `tests/telemetry/test_usage_error_report.py`
  - Verification: `$ uv run pytest tests/telemetry/test_usage_error_report.py -k test_loki_otlp_underscore_stream_labels_are_parsed -q`
- [x] 1.2 Update `_field()` in `src/devops_cli/telemetry/usage_error_report.py` to check `usage_<name>` labels
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_usage_error_report.py -q && uv run mypy --strict src/devops_cli/telemetry/usage_error_report.py`
