# Tasks

## 1. Behavior

- [x] 1.1 Write a failing test that scrapes the real metrics server for the new series
  - Verification: `$ uv run pytest tests/server/test_service_metrics_server.py -k "process or gc"`
- [x] 1.2 Register the three collectors in `start_metrics_server`
  - Verification: `$ uv run pytest tests/server/test_service_metrics_server.py`

## 2. Documents

- [x] 2.1 Add the scenario to the requirement of the capability
  - Verification: `$ uv run devops openspec validate`
