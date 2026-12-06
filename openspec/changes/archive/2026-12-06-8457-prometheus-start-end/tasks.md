# Tasks

## 1. Behavior

- [x] 1.1 Write failing CLI tests in `tests/commands/test_prometheus.py`
  - Verification: `$ uv run pytest -n 0 -q tests/commands/test_prometheus.py`
- [x] 1.2 Implement `parse_time_option` in `client.py`, update `query_range` and `analyze` in `commands/prometheus.py`, and add unit tests
  - Verification: `$ uv run pytest -n 0 -q tests/commands/test_prometheus.py tests/prometheus/`

## 2. Documents

- [x] 2.1 Update `HELP.prometheus` and `ERRORS.prometheus`, regenerate docs, and update `monitoring-api-commands` spec
  - Verification: `$ uv run devops docs check && make lint`
