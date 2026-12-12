# Spec Delta

## ADDED Requirements

### Requirement: The upstream status panels filter only labels the metric carries

Panels 22 and 23 of `k8s/devops/dashboards/project-metrics.json` SHALL select `devops_cli_upstream_service_status` with `job` and `service` only, and with no `repo` matcher.

#### Scenario: The upstream status cases match the changed panel expressions

- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs with the first group of `tests/fixtures/dashboard_queries/project-metrics.yaml` changed to input series with no `repo` label
- **THEN** the test passes, and each expected sample of the GitHub and Cloudflare cases carries `job` and `service` with no `repo`

#### Scenario: The live lint reports no absent label on the panels

- **WHEN** `uv run devops grafana dashboards lint --live k8s/devops/dashboards/project-metrics.json` runs against a Prometheus that returns `job` and `service` for `devops_cli_upstream_service_status`
- **THEN** the lint reports no finding for panels 22 and 23
