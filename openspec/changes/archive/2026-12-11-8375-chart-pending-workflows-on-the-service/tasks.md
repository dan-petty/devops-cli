# Tasks: Chart Pending Workflows on the Service dashboard (#8375)

- [x] Add `Queue: pending workflows` timeseries panel to `k8s/devops/dashboards/roadmap-service-telemetry.json`.
- [x] Add promtool test case to `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`.
- [x] Verify with `devops grafana dashboards lint` and `pytest tests/prometheus/test_dashboard_queries.py`.
