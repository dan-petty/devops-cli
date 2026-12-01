# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the rules and the chart queries
  - Verification: `$ uv run devops ci test tests/grafana/test_service_dashboard.py`
- [x] 1.2 Record the sums by label and filter them in the charts
  - Verification: `$ uv run devops ci test tests/prometheus/test_dashboard_queries.py`

## 2. Documents

- [x] 2.1 Document the rules in `k8s/README.md`
  - Verification: `$ uv run devops ci docs`
