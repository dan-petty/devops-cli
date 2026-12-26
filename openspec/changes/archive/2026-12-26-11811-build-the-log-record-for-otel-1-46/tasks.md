# Tasks

## 1. The log bridge gives the span in the context

Kind: behavior. Reads: `opentelemetry.trace`. Changes: `src/devops_cli/telemetry/logging_bridge.py`, `tests/telemetry/test_telemetry_logging_bridge.py`, `tests/telemetry/test_telemetry_collector_export.py`, `tests/telemetry/test_otlp_exporter_contract.py`.

- [x] 1.1 Add `test_the_log_entry_holds_its_span_in_the_context`. With the bridge before the change, two of its three cases fail on the version of the lock file.
  - Verification: `$ uv run pytest -n 0 tests/telemetry/test_telemetry_logging_bridge.py`
- [x] 1.2 Give the span to `LogRecord` in `context`, and use the same form in the two tests that build a `LogRecord`.
  - Verification: `$ uv run pytest -n 2 tests/telemetry`
