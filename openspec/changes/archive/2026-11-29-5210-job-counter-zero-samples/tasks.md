# Tasks

## 1. Behavior

- [x] 1.1 Add failing fake-exporter tests in `tests/telemetry/test_telemetry_instruments.py` for zero samples before first increment, matching attributes, empty label sets, and non-counter rejection
  - Verification: `$ uv run pytest tests/telemetry/test_telemetry_instruments.py`
- [x] 1.2 Add `prime_counter` in `src/devops_cli/telemetry/instruments.py`
  - Verification: `$ uv run pytest tests/telemetry/test_telemetry_instruments.py tests/telemetry/test_telemetry.py`

## 2. Documents

- [x] 2.1 Archive the OpenSpec change and verify CI gates pass
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree,constructs`
