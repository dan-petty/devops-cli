# Tasks: Read runs in flight from roadmap pods (#8374)

- [x] Add `Runs in flight: running row pods by repository and row` stat panel to `k8s/devops/dashboards/roadmap-service-telemetry.json`.
- [x] Add promtool test case to `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`.
- [x] Verify with `devops grafana dashboards lint` and `pytest tests/prometheus/test_dashboard_queries.py`.
