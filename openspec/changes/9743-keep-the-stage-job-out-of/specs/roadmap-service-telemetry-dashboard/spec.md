## MODIFIED Requirements

### Requirement: Shared recording rules keep their selector
The three shared recording rules in `k8s/devops/monitoring/prometheus-rules-values.yaml` MUST keep their `job=~"roadmap-service|roadmap-.+"` selector and recorded series names, and the budget used ratio MUST also select `job!="roadmap-stage"`. `RoadmapServiceJobsFailing` MUST keep its alert name, labels, and threshold.

#### Scenario: A row pod feeds the shared recording rule and alert
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules` with a `roadmap-refine` row pod series
- **THEN** `repo_lane_row:devops_cli_service_jobs_total:increase1h` is produced and `RoadmapServiceJobsFailing` fires with its expected labels and threshold

#### Scenario: A stage Job's reading stays out of the ratio
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules` with a `roadmap-service` spent count of 250 of a limit of 500 and a `roadmap-stage` spent count of 450 of a limit of 500
- **THEN** `service:devops_cli_service_budget_requests_per_limit:ratio` is 0.5, the reading of the Service alone
