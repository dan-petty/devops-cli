# Design

## Decisions
- Use `histogram_avg(sum by (repo, row) (increase(devops_cli_roadmap_row_seconds{job=~"$job",repo=~"$repo"}[$__range])))` for the timing panel (`id: 38`) in `k8s/devops/dashboards/roadmap-service-telemetry.json`, matching the native histogram pattern used elsewhere in the dashboard.
- Keep all three shared recording rules (`job=~"roadmap-service|roadmap-.+"`) and `RoadmapServiceJobsFailing` in `k8s/devops/monitoring/prometheus-rules-values.yaml` unchanged.
- Keep `CONST_SERVICE_METRIC_JOB_SECONDS` emitted by the Service `/metrics` endpoint while lanes still run, and exclude it as superseded by `devops_cli_roadmap_row_seconds` in `test_cli_dashboard_service_row_reads_each_series_of_the_service`.

## Rejected alternatives
- Adding an Argo custom duration gauge via `{{workflow.duration}}`: unnecessary because `devops_cli_roadmap_row_seconds` is already emitted with `repo`, `row`, and `result` labels and row WorkflowTemplates do not yet exist (deferred panels tracked in `#8004`, `#8374`, `#8375`, `#8376`).
- Deriving duration from pod start time: restarts and image pulls distort the measurement.
