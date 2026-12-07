# Spec Delta

## ADDED Requirements

### Requirement: The person cause inflow alert is a rule of the product file
The group `roadmap-person-cause` of `serverFiles.devops_cli_alerting_rules.yml` SHALL hold the alert `RoadmapPersonCauseInflowHigh`, which fires with the severity `warning` and no wait when `sum(increase(devops_cli_roadmap_person_cause_inflow_total{job=~"roadmap-service|roadmap-.+"}[24h]))` is above 24. No `PrometheusRule` object SHALL hold it.

#### Scenario: 25 items in 24 hours
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with 25 items in 24 hours
- **THEN** the alert fires, and it stays quiet at 24 items and for a series of `job="devops-cli"`

#### Scenario: A row pod
- **WHEN** the promtool case holds a series of `job="roadmap-refine"` with 48 items in 24 hours
- **THEN** the alert fires
