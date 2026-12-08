## ADDED Requirements

### Requirement: Job grade alerting rules and promtool cases
Group `roadmap-job-grades` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL include `RoadmapJobGradeDrop`, `RoadmapJobBroken`, `RoadmapJobInfraShare`, and `RoadmapJobResultsMissing` with `severity: warning` and descriptions ending in `(docs/CLUSTER.md, Roadmap service)` after its recording rules, adding no new recording rule.

#### Scenario: Promtool verifies firing and quiet alert cases
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules` on `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml`
- **THEN** each alert fires in its firing case (`wilson_upper < clamp_max(grade offset 3d, 90) / 100` with `attempts >= 30` for `RoadmapJobGradeDrop`; `sum6h >= 5` and `successes == 0` for `RoadmapJobBroken`; `infra_share > 0.20` and `all_attempts >= 10` for `RoadmapJobInfraShare`; `count1m` present in `7d` and absent in `3h` with `up == 1` for `RoadmapJobResultsMissing`)
- **AND** each alert stays quiet in its quiet case (including 29 attempts for `RoadmapJobGradeDrop` and zero 7-day samples for `RoadmapJobResultsMissing`)

#### Scenario: Documentation tables and lint pass
- **WHEN** `uv run pytest tests/prometheus/ -q` and `make lint` run on the change
- **THEN** `test_every_active_product_alert_has_a_row_in_the_alerting_table` and all lint hooks exit 0 with matching rows in `k8s/README.md` and `docs/CLUSTER.md`
