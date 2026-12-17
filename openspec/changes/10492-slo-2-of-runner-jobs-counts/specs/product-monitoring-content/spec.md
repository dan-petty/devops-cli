## ADDED Requirements

### Requirement: SLO 2 counts each runner Job row and review Jobs
The `error_query` and `total_query` of SLO 2 SHALL select the runner Jobs of each row of CronJob
`devops-cli-runner` and the review Jobs named `review-<pull>-<head>`. The counted rows are
`devops-cli-implement-*`, `devops-cli-runner-*`, `devops-cli-fix-checks-*`,
`devops-cli-fix-conflict-*`, `devops-cli-docs-audit-*`, `devops-cli-infra-plan-*` and
`devops-cli-infra-apply-*`. The queries SHALL NOT count an Argo Workflow run.

#### Scenario: Promtool evaluates a slow Job of each counted kind
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the
  `runner-jobs-duration` promtool cases
- **THEN** the command exits 0 and the cases count a slow Job of each of
  `devops-cli-implement-*`, `devops-cli-runner-*`, `devops-cli-fix-checks-*`,
  `devops-cli-fix-conflict-*`, `devops-cli-docs-audit-*`, `devops-cli-infra-plan-*`,
  `devops-cli-infra-apply-*` and `review-<pull>-<head>`

### Requirement: A failed Job does not count in SLO 2
The `error_query` and `total_query` of SLO 2 SHALL exclude a Job with no completion time, such as a
failed Job whose `kube_job_status_completion_time` is 0.

#### Scenario: Promtool evaluates a failed Job with completion time 0
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the
  `runner-jobs-duration` promtool case with a failed Job whose
  `kube_job_status_completion_time` is 0
- **THEN** the command exits 0 and the total count includes only the Jobs with a completion time
  greater than 0

### Requirement: RunnerJobsDuration fires for each counted Job kind
The promtool case file `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml` SHALL
hold a case that fires `RunnerJobsDuration` for a slow Job of each kind that SLO 2 counts.

#### Scenario: Run the promtool suite
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0 and the suite holds a firing case for each of
  `devops-cli-implement-*`, `devops-cli-runner-*`, `devops-cli-fix-checks-*`,
  `devops-cli-fix-conflict-*`, `devops-cli-docs-audit-*`, `devops-cli-infra-plan-*`,
  `devops-cli-infra-apply-*` and `review-<pull>-<head>`

### Requirement: SLO 2 spec renders to valid Prometheus rules
The SLO 2 spec SHALL render to valid Prometheus rules with the updated queries.

#### Scenario: Render the SLO and validate the rules
- **WHEN** `uv run pre-commit run sloth-render --hook-stage manual --all-files` and
  `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` run
- **THEN** both commands exit 0 and `k8s/devops/monitoring/prometheus-rules-values.yaml` holds the
  rendered Sloth groups of SLO 2

### Requirement: SLO 2 text names the counted units and the failed Job rule
The SLO 2 description in `k8s/devops/monitoring/slos/runner-jobs-duration.yaml`, the SLO 2 row of
the Service levels table of `k8s/README.md` and the sentence under that table SHALL name the
counted runner Job rows and the review Jobs, and SHALL state that a failed Job does not count. They
SHALL keep the statement that a window with no completed runner Job reads an error ratio of 0.

#### Scenario: Render the SLO and check the SLO 2 documentation
- **WHEN** `uv run pre-commit run sloth-render --hook-stage manual --all-files` and
  `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` run
- **THEN** both commands exit 0 and the SLO 2 description and the SLO 2 row and sentence of
  `k8s/README.md` name the counted Jobs and state that a failed Job does not count

### Requirement: The project review SLO 2 fact counts each runner Job row and review Jobs
The shipped fact `prometheus.runner_jobs_slo2` SHALL count the runner Jobs of each row of CronJob
`devops-cli-runner` and the review Jobs named `review-<pull>-<head>`, and SHALL leave out a Job
whose `kube_job_status_completion_time` is 0.

#### Scenario: Promtool evaluates the SLO 2 fact with a review Job
- **WHEN** promtool evaluates the query of the shipped `prometheus.runner_jobs_slo2` over fixture
  series of a slow `review-<pull>-<head>` Job and a fast `devops-cli-fix-checks-*` Job that end in
  the window
- **THEN** the value is 0.5

#### Scenario: Promtool evaluates the SLO 2 fact with only a failed Job
- **WHEN** the fixture series hold only a failed `devops-cli-implement-*` Job whose
  `kube_job_status_completion_time` is 0
- **THEN** the query gives no series
