# Change: Add Steward Rows panels and alerts for resolve and split rows (#4822)

## Why

The `roadmap-pipeline` Grafana dashboard (`k8s/devops/dashboards/roadmap-pipeline.json`) and product alerting rules (`k8s/devops/monitoring/prometheus-rules-values.yaml`) currently lack visibility into the steward rows (`resolve` and `split`): inbox backlog by kind, steward row runs by result, daily steward spend, 7-day resolve useful share, and alerts for excess steward spend or resolve failures across two 4-hour schedule periods.

## What Changes

- Add the `Steward Rows` row to `k8s/devops/dashboards/roadmap-pipeline.json` with four panels: `Steward Inbox by Kind`, `Steward Row Runs by Result`, `Steward Row Spend`, and `Steward Useful Share`.
- Extend the dashboard `$job` template variable query to include `devops_cli_service_jobs_total`.
- Add the `roadmap-stewards` alert group to `k8s/devops/monitoring/prometheus-rules-values.yaml` with `RoadmapStewardSpendDailyHigh` (> 1 USD in 24h) and `RoadmapResolveNoSuccess` (no `resolve` success in 8h).
- Add `promtool` unit test cases in `tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` and wire them into `tests/prometheus/test_k8s_monitoring_alerting.py`, plus panel cases in `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`.
- Add runbook rows for both alerts in `k8s/README.md`.

## Impact

- Modified: `k8s/devops/dashboards/roadmap-pipeline.json`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/README.md`, `tests/prometheus/test_k8s_monitoring_alerting.py`, `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`, `openspec/specs/roadmap-pipeline-dashboard/spec.md`.
- Added: `tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml`.
