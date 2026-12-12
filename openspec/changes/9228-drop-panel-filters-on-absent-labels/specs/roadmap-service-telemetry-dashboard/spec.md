# Spec Delta

## ADDED Requirements

### Requirement: The webhook delivery panels filter only labels the metric carries

Panels 46 and 61 of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL select `devops_cli_service_webhook_deliveries_total` with no `repo` matcher, and SHALL keep the `repo` matcher on `devops_cli_service_jobs_total`.

#### Scenario: The webhook cases match the changed panel expressions

- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs with the new cases of panel 61 target B and panel 46 targets A, B and C in `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`, whose input series carry `provider`, `event` and `outcome` with no `repo`
- **THEN** the test passes, each case `expr` equals the query of its target, and no expected sample carries a `repo` label

#### Scenario: The live lint reports no absent label on the panels

- **WHEN** `uv run devops grafana dashboards lint --live k8s/devops/dashboards/roadmap-service-telemetry.json` runs against a Prometheus that returns `provider`, `event` and `outcome` for `devops_cli_service_webhook_deliveries_total`
- **THEN** the lint reports no finding for panels 46 and 61
