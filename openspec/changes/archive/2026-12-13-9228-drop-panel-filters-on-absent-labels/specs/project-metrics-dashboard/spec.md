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

## MODIFIED Requirements

### Requirement: An upstream status panel shows the status of the last hour
The panels "GitHub published service status" and "Cloudflare published service status" SHALL read `last_over_time(devops_cli_upstream_service_status{job="$job",service="<service>"}[1h])` as an instant query, with no `max(`, so each shows the last status sent in the last hour, and no data when none was sent in it.

#### Scenario: An old outage and a new status
- **WHEN** an old series of `github` with the label `indicator="major"` ends, and the series of `github` holds 0 at the time of the read
- **THEN** the panel "GitHub published service status" shows 0

#### Scenario: No status in the last hour
- **WHEN** the last status of `github` was sent more than one hour before the read
- **THEN** the panel "GitHub published service status" shows no data
