# Proposal: #4577

## Why
When roadmap rows run in their own pods instead of the Service lanes, the timing panel in `k8s/devops/dashboards/roadmap-service-telemetry.json` loses its `devops_cli_service_job_seconds_total` source.

## What Changes
- Point the timing panel in `k8s/devops/dashboards/roadmap-service-telemetry.json` at the existing `devops_cli_roadmap_row_seconds` native histogram grouped by `repo` and `row`, and add `devops_cli_roadmap_row_seconds` to the `$repo` variable query.
- Update `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml` to test the new histogram timing query with `roadmap-service` and `roadmap-refine` series.
- Add a `roadmap-refine` row-pod case in `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml` confirming `repo_lane_row:devops_cli_service_jobs_total:increase1h` and `RoadmapServiceJobsFailing` continue to operate unchanged.
- Exclude `CONST_SERVICE_METRIC_JOB_SECONDS` from the `Roadmap Service` row coverage check in `tests/grafana/test_grafana_dashboards.py`.

## Capabilities
- `roadmap-service-telemetry-dashboard`: Timing panel reads `devops_cli_roadmap_row_seconds` by `repo` and `row`.

## Impact
- `k8s/devops/dashboards/roadmap-service-telemetry.json`
- `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`
- `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml`
- `tests/grafana/test_grafana_dashboards.py`

## Feasibility
Confirmed against `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/roadmap/run.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, and `promtool test rules`: `devops_cli_roadmap_row_seconds` already carries `repo`, `row`, and `result` labels, and the shared recording rules already select `job=~"roadmap-service|roadmap-.+"`.

## Existing Tool Considered
Argo Workflows (`in-use` per alternatives check) and Prometheus native histograms (`histogram_avg`) via existing `devops_cli_roadmap_row_seconds`; no custom workflow metric or bespoke collector is needed.
