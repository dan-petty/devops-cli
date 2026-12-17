# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests of the mean latency
  - Verification: `$ uv run pytest tests/grafana/test_service_dashboard.py -k mean_latency`
- [x] 1.2 Add the field `latency_mean` and its chart
  - Verification: `$ uv run pytest tests/grafana/test_service_dashboard.py`

## 2. Documents

- [x] 2.1 Say in docs/DESIGN.md what `latency_mean` does
  - Verification: `$ uv run devops docs check`
