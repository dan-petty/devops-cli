# prometheus-job-grades Specification

## Purpose

Define Prometheus recording rules computing 6h, 24h, and 7d roadmap job attempts, success ratios, Wilson 95% bounds, point and gated grades, infrastructure shares, and per-success resources from Loki one-minute series.

## Requirements

### Requirement: Prometheus ratio, Wilson, and grade recording rules
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL include group `roadmap-job-grades` in `serverFiles.devops_cli_alerting_rules.yml` computing 6h, 24h, and 7d scored attempts (`infra="false"`), successes, first-pass attempts, infrastructure share, `p`, Wilson 95% bounds (`z = 1.96`), point grades (`100`, `90`, `80`, `70`, `60`, `0`), and 30-attempt-gated grades.

#### Scenario: Promtool rules check and multi-window unit tests pass
- **WHEN** `promtool test rules` runs `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml` covering 22 of 25 successes, under-30 attempt gating, infrastructure cuts, all grade bands, and per-success resource ratios
- **THEN** all `promtool check rules`, `promtool test rules`, `MAX_PROMTOOL_ROUNDS`, and `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` checks pass

### Requirement: Loki 1-minute recording rules for roadmap job result lines
`k8s/devops/monitoring/loki-rules-values.yaml` SHALL define ConfigMap `loki-rules-devops-cli` (`devops-cli.yaml`) under `extraObjects.loki-rules-devops-cli` containing one 1-minute Loki recording rule group emitting `devops_cli:job_attempts:count1m`, `devops_cli:job_tokens:sum1m`, `devops_cli:job_seconds:sum1m`, `devops_cli:job_cost_usd_micros:sum1m`, `devops_cli:job_model_calls:sum1m`, and `devops_cli:job_gh_requests:sum1m` keyed by `roadmap_job`, `repo`, `infra`, `success`, and `first_pass`.

#### Scenario: Helm renders the Loki recording rules ConfigMap in Monolithic mode
- **WHEN** `helm template` renders chart `grafana-community/loki` `21.6.6` with `infra/helm/loki/values.yaml` (`deploymentMode: Monolithic`) and `k8s/devops/monitoring/loki-rules-values.yaml`
- **THEN** `helm template` exits 0 and renders ConfigMap `loki-rules-devops-cli` containing `devops-cli.yaml` with the six recording rules and `uv run devops docs check` passes

### Requirement: Job grade alerting rules and promtool cases
Group `roadmap-job-grades` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL include `RoadmapJobGradeDrop`, `RoadmapJobBroken`, `RoadmapJobInfraShare`, and `RoadmapJobResultsMissing` with `severity: warning` and descriptions ending in `(docs/CLUSTER.md, Roadmap service)` after its recording rules, adding no new recording rule. `RoadmapJobResultsMissing` SHALL hold the time `for: 15m`, so its description and the rows of `k8s/README.md` and `docs/CLUSTER.md` name the hold time.

#### Scenario: Promtool verifies firing and quiet alert cases
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules` on `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml`
- **THEN** each alert fires in its firing case (`wilson_upper < clamp_max(grade offset 3d, 90) / 100` with `attempts >= 30` for `RoadmapJobGradeDrop`; `sum6h >= 5` and `successes == 0` for `RoadmapJobBroken`; `infra_share > 0.20` and `all_attempts >= 10` for `RoadmapJobInfraShare`; `count1m` present in `7d`, absent in `3h`, `up == 1` and 5 or more ended runs of the result-writing templates in `3h` for `RoadmapJobResultsMissing`)
- **AND** each alert stays quiet in its quiet case (including 29 attempts for `RoadmapJobGradeDrop` and zero 7-day samples for `RoadmapJobResultsMissing`)

#### Scenario: Documentation tables and lint pass
- **WHEN** `uv run pytest tests/prometheus/ -q` and `make lint` run on the change
- **THEN** `test_every_active_product_alert_has_a_row_in_the_alerting_table` and all lint hooks exit 0 with matching rows in `k8s/README.md` and `docs/CLUSTER.md`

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

### Requirement: Spend-limit result count recording rule
The Loki recording rule group `roadmap-job-results` SHALL record `devops_cli:job_spend_limit:count1m`, a one-minute count of the roadmap job result lines with the failure class `spend_limit`, keyed by `roadmap_job` and `repo`. It SHALL use the selector and pipeline of `devops_cli:job_attempts:count1m` and filter `class="spend_limit"`.

#### Scenario: The Loki rule file holds the spend-limit rule
- **WHEN** `uv run pre-commit run check-yaml --all-files` runs over `k8s/devops/monitoring/loki-rules-values.yaml`
- **THEN** the YAML check passes and group `roadmap-job-results` holds `devops_cli:job_spend_limit:count1m` with the selector of `devops_cli:job_attempts:count1m`, the labels `roadmap_job` and `repo`, and the filter `class="spend_limit"`

#### Scenario: The deployed rule counts the historical stage result line
- **WHEN** after the release, an agent runs the new LogQL expression against Loki for 2027-01-02T10:15:00Z to 2027-01-02T10:25:00Z
- **THEN** the query returns 1 for the stage Job of `dan-petty/devops-cli`
