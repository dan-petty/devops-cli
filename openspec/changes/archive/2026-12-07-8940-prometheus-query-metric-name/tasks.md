# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit tests for `PrometheusSeries.series_str`, metric-name table output, `--format json` / `--json`, and `--help` (#8940)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/models/test_prometheus_models.py tests/commands/test_prometheus.py`
- [x] 1.2 Implement `PrometheusSeries.series_str`, use it in `query` and `query-range`, and add `--format` / `--json` options
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/models/test_prometheus_models.py tests/commands/test_prometheus.py`

## 2. Documents

- [x] 2.1 Regenerate `docs/commands/prometheus.md` and validate/archive OpenSpec
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs generate && grep -c -- '--format' docs/commands/prometheus.md && UV_COMPILE_BYTECODE=0 make lint`
