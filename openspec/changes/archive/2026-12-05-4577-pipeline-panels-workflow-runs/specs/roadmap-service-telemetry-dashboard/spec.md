## ADDED Requirements

### Requirement: Timing panel reads row-seconds histogram
The timing panel query in `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL read the `devops_cli_roadmap_row_seconds` histogram grouped by `repo` and `row`, selecting `job=~"$job"` and `repo=~"$repo"`.

#### Scenario: A finished row pod
- **WHEN** `promtool test rules` evaluates the timing panel query against a `devops_cli_roadmap_row_seconds` histogram sample with sum 90 and count 1 for a `roadmap-refine` row pod
- **THEN** the query returns 90 seconds for that repository and row

### Requirement: Shared recording rules keep their selector
The three shared recording rules in `k8s/devops/monitoring/prometheus-rules-values.yaml` MUST keep their `job=~"roadmap-service|roadmap-.+"` selector and recorded series names, and `RoadmapServiceJobsFailing` MUST keep its alert name, labels, and threshold.

#### Scenario: A row pod feeds the shared recording rule and alert
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules` with a `roadmap-refine` row pod series
- **THEN** `repo_lane_row:devops_cli_service_jobs_total:increase1h` is produced and `RoadmapServiceJobsFailing` fires with its expected labels and threshold

## MODIFIED Requirements

### Requirement: The Service row charts the deferred counters
The `Roadmap Service` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL chart `devops_cli_service_implement_jobs_total`, `devops_cli_service_implement_repair_rounds_total`, `devops_cli_service_implement_tokens_total`, and `devops_cli_service_implement_consecutive_failures`, leaving `deferred_metrics` empty and excluding `CONST_SERVICE_METRIC_JOB_SECONDS` (superseded by `devops_cli_roadmap_row_seconds`) in `test_cli_dashboard_service_row_reads_each_series_of_the_service`.

#### Scenario: Deferred service counters are charted
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k test_cli_dashboard_service_row_reads_each_series_of_the_service` runs
- **THEN** `queried == declared` holds with `CONST_SERVICE_METRIC_JOB_SECONDS` excluded as superseded
