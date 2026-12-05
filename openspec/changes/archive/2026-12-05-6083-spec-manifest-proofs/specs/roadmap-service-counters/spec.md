## MODIFIED Requirements

### Requirement: Panel for closed items
The dashboard `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL chart `devops_cli_service_roadmap_items_closed_total` by `repo` and `reason` in the row "Roadmap Service".

#### Scenario: The dashboard row queries the counter
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-service-telemetry.json` runs
- **THEN** the row "Roadmap Service" includes a `short` panel querying `devops_cli_service_roadmap_items_closed_total` with `job=~"$job"`, grouped by `repo` and `reason`, with zero lint errors
