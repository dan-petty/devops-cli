## MODIFIED Requirements

### Requirement: Job grade alerting rules and promtool cases
Group `roadmap-job-grades` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL include `RoadmapJobGradeDrop`, `RoadmapJobBroken`, `RoadmapJobInfraShare`, and `RoadmapJobResultsMissing` with `severity: warning` and descriptions ending in `(docs/CLUSTER.md, Roadmap service)` after its recording rules, adding no new recording rule. `RoadmapJobResultsMissing` SHALL hold the time `for: 15m`, so its description and the rows of `k8s/README.md` and `docs/CLUSTER.md` name the hold time.

#### Scenario: Promtool verifies firing and quiet alert cases
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules` on `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml`
- **THEN** each alert fires in its firing case (`wilson_upper < clamp_max(grade offset 3d, 90) / 100` with `attempts >= 30` for `RoadmapJobGradeDrop`; `sum6h >= 5` and `successes == 0` for `RoadmapJobBroken`; `infra_share > 0.20` and `all_attempts >= 10` for `RoadmapJobInfraShare`; `count1m` present in `7d`, absent in `3h`, `up == 1` and 5 or more ended runs of the result-writing templates in `3h` for `RoadmapJobResultsMissing`)
- **AND** each alert stays quiet in its quiet case (including 29 attempts for `RoadmapJobGradeDrop` and zero 7-day samples for `RoadmapJobResultsMissing`)

#### Scenario: Documentation tables and lint pass
- **WHEN** `uv run pytest tests/prometheus/ -q` and `make lint` run on the change
- **THEN** `test_every_active_product_alert_has_a_row_in_the_alerting_table` and all lint hooks exit 0 with matching rows in `k8s/README.md` and `docs/CLUSTER.md`

## ADDED Requirements

### Requirement: RoadmapJobResultsMissing fires only when roadmap jobs ended
The alert `RoadmapJobResultsMissing` SHALL fire only when 5 or more runs of `roadmap-alternatives`, `roadmap-implement`, `roadmap-refine` or `roadmap-stage` ended in the last 3 hours, and it SHALL stay quiet when no such run ended.

#### Scenario: No ended run in 3 hours keeps the alert quiet
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k promtool` runs the case of `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml` that supplies a result sample more than 3 hours and less than 7 days before the evaluation, `up{job="roadmap-service"} == 1` and no ended run of the four templates in 3 hours
- **THEN** promtool reports `RoadmapJobResultsMissing` quiet, though the rule without the run condition reports it active in that case

#### Scenario: Runs of roadmap-sweep alone keep the alert quiet
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k promtool` runs the case of `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml` that supplies 5 or more ended runs of `roadmap-sweep` in 3 hours and no result sample in 3 hours
- **THEN** promtool reports `RoadmapJobResultsMissing` quiet, because `roadmap-sweep` writes no result line

### Requirement: RoadmapJobResultsMissing counts ended runs and holds for 15 minutes
The run condition of `RoadmapJobResultsMissing` SHALL count the runs in the phases `Succeeded`, `Failed` and `Error` of namespace `devops` from `argo_workflows_workflowtemplate_triggered_total` over the last 3 hours, and the alert SHALL hold for 15 minutes before it fires.


#### Scenario: Five ended runs with no result sample
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k promtool` runs the case of `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml` that supplies 5 ended runs of the four templates in 3 hours, no result sample in 3 hours and `up{job="roadmap-service"} == 1` at least 15 minutes past the last sample
- **THEN** promtool reports `RoadmapJobResultsMissing` active, and its annotations name the four templates and the 15-minute hold time
