# Tasks

## 1. The two gauge panels (other)

- [x] 1.1 Give the case of `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml` three sweep pods, and see it fail with the old queries
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_dashboard_queries.py -k roadmap-service-telemetry`
- [x] 1.2 Read the newest pod in the panels of the unchecked items and of the oldest check age in `k8s/devops/dashboards/roadmap-service-telemetry.json`
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards`
