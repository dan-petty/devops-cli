# product-monitoring-content Specification

## Purpose
Where the monitoring content of the devops-cli product lives: the Grafana dashboards and the Prometheus alert rules that read the `devops_cli_*` series. devops-cli holds the product content, and the environment repository holds the monitoring content of the cluster.

## Requirements

### Requirement: The product dashboards have their own generator
`k8s/devops/dashboards/kustomization.yaml` SHALL generate one ConfigMap per dashboard JSON file in namespace `monitoring`, each named `grafana-devops-cli-<file stem>`, with no content hash, with the label `grafana_dashboard: "1"` and with the annotation `grafana_folder: "dan-petty/devops-cli"`, holding the JSON filename as its single data key. The environment repository applies that folder.

#### Scenario: The generators of the dashboards
- **WHEN** `kubectl kustomize k8s/devops/dashboards` renders the folder
- **THEN** the output has one ConfigMap `grafana-devops-cli-<file stem>` for each JSON file of the folder, each with one key for its JSON file, namespace `monitoring`, the sidecar label and folder annotation, no content hash, and encoded JSON size under 245,760 bytes

### Requirement: Application devops does not own the product dashboards
`k8s/devops/kustomization.yaml` SHALL NOT reach `k8s/devops/dashboards`, because then two Applications own the dashboard ConfigMaps and sync them in turn.

#### Scenario: Application devops leaves the ConfigMap to Application monitoring
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the render holds no ConfigMap with the label `grafana_dashboard: "1"`

### Requirement: The product alert rules have their own values file
The product rule file `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold, under `serverFiles.devops_cli_alerting_rules.yml`, each rule group that selects a `devops_cli_` series and the 12 `sloth-slo-*` groups rendered from the four SLO specs.

#### Scenario: The product file holds the groups that watch a devops_cli series
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, and the product file holds each group that selects a `devops_cli_` series and the 12 `sloth-slo-*` groups

### Requirement: The shared row work series have a recording group
The group `roadmap-service-recording` of `serverFiles.devops_cli_alerting_rules.yml` SHALL hold one recording rule for each covered row work selector: the failed jobs of the last hour, the budget used ratio and the suspended rows. Each of these rules SHALL select `job=~"roadmap-service|roadmap-.+"`. The budget used ratio SHALL also select `job!~"roadmap-stage|roadmap-implement|roadmap-fix-checks|roadmap-fix-conflict"`.

#### Scenario: The recording group holds one rule for each covered selector
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases of the group `roadmap-service-recording`
- **THEN** the command exits 0, and the group holds one rule for the failed jobs of the last hour, one rule for the budget used ratio and one rule for the suspended rows

#### Scenario: A Job reading does not change the ratio
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of a spent count of 250 requests of a limit of 500 for job `roadmap-service`, beside spent counts of 450, 400, 350 and 300, each of a limit of 500, for the jobs `roadmap-stage`, `roadmap-implement`, `roadmap-fix-checks` and `roadmap-fix-conflict`
- **THEN** the command exits 0, and the case records `service:devops_cli_service_budget_requests_per_limit:ratio` at 0.5, the reading of the Service alone, and not 0.9

#### Scenario: Each rule carries its own name and expression
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, the failed jobs rule is `repo_lane_row:devops_cli_service_jobs_total:increase1h` and keeps the `result` label, the suspended rows rule is `repo_row_class:devops_cli_service_job_suspended:max`, and the budget rule is `service:devops_cli_service_budget_requests_per_limit:ratio` and divides the maximum of `devops_cli_service_budget_spent_requests` by the maximum of `devops_cli_service_budget_limit_requests`

#### Scenario: The replicas of the Service do not add up
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of two replicas that each read 300 requests of a limit of 500, beside a third replica that reports only the limit
- **THEN** the command exits 0, and the case records `service:devops_cli_service_budget_requests_per_limit:ratio` at 0.6

### Requirement: A recording rule name has three parts
Each `record` value of the product rule file SHALL have the form `level:metric:operations`, with exactly two colons and no empty or non-identifier part. A ratio SHALL name its two metrics with `_per_` and its operation `ratio`.

#### Scenario: The check parses each record name
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, and a record value without exactly two colons or with an empty or non-identifier part fails the check

### Requirement: A recording rule is not an alert
The alert-rule checks of the monitoring tests SHALL count only the rules that hold an `alert` key, so a recording rule needs no severity, no row in the Alerting table and no `alert_rule_test` case.

#### Scenario: The alert checks skip a recording rule
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, and a recording rule that reaches the alert-rule list or the baseline rule set fails the check

### Requirement: The monitoring tests count each recorded series as served
`SERVED_SERIES` SHALL hold each `record` name of every group of the product rule file, including the 12 `sloth-slo-*` groups, and each metric that their rules select.

#### Scenario: A recorded series that nothing serves fails
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, and a record name or a selected metric outside `SERVED_SERIES` fails the check

### Requirement: The recording cases stay within the rounds bound
The promtool test file of `roadmap-service-recording` SHALL hold a `promql_expr_test` case for each of its recording rules, and each case SHALL end within `MAX_PROMTOOL_ROUNDS` rounds of its group.

#### Scenario: The cases of the recording group pass
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, each record value has a case, and a case that evaluates more rounds than `MAX_PROMTOOL_ROUNDS` fails the check

### Requirement: One promtool case file for each SLO
`promtool check rules` and `promtool test rules` MUST pass on the four Sloth SLO rule sets, with one case file for each SLO, and each case MUST end within the rounds bound of the monitoring tests.

#### Scenario: Each SLO has a case file
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, `promtool check rules` and `promtool test rules` exit 0, and each alert of the four Sloth SLO sets has a case

#### Scenario: A case of days keeps its short window
- **WHEN** the command runs the case of a 1-day or a 3-day long window
- **THEN** the command exits 0, the file evaluates its rules each 5 minutes, each case samples each minute, the 5-minute short window holds five samples, and the case ends within the rounds bound

### Requirement: One place for each SLO objective
The four SLO rows of the Service levels section of `k8s/README.md` that this change covers SHALL name the spec of each SLO and hold no objective and no window, and the SLO 5 row SHALL keep its objective until its own spec holds it.

#### Scenario: Each objective has one place
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command exits 0, each of the four SLO rows of this change names its spec, none of the four holds an objective percentage or a window, and the SLO 5 row keeps its objective

### Requirement: A runbook row for each SLO alert
The Alerting table of `k8s/README.md` SHALL give a row for each alert of the four Sloth SLO alert groups, and each row SHALL render every cell of the header.

#### Scenario: Each SLO alert has a row
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, and each alert name of the four `sloth-slo-alerts-*` groups has a row that renders every column of the `Alert | Fires when | For | Severity | Do this` header

### Requirement: Each row of the Alerting table fits its header
Each row of the Alerting table of `k8s/README.md` SHALL have no more cells than its header.

#### Scenario: A row with one cell too many
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` reads a row that holds more cells than the header
- **THEN** the check fails and names the row

### Requirement: Each product SLO has one Sloth spec
The product SHALL hold one Sloth `prometheus/v1` spec under `k8s/devops/monitoring/slos/` for each of the four SLOs, and each spec SHALL name its service, the objective of its SLO and the 28-day window.

#### Scenario: Each SLO has one spec
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the command exits 0, and the four specs of the folder load and render

### Requirement: Duplicate Job series collapse before the duration join and total count
The `runner-jobs-duration` spec SHALL collapse duplicate time series per `job_name` with `max by (job_name)` on each side of the `error_query` subtraction and on the completion metric inside `total_query`.

#### Scenario: Duplicate Job series do not fail the ratio or inflate the count
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs with two `kube_job_status_start_time` and two `kube_job_status_completion_time` series for the same `job_name`
- **THEN** the command exits 0 and the recorded error ratio equals the ratio over distinct Jobs

### Requirement: Each alert row gives a Do this step
Each row of the alert table under `## Alerting` in `k8s/README.md` and `### Alerts` in `docs/CLUSTER.md` SHALL include a `Do this` column with a non-empty action step, and every product alert rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL have a row with a non-empty `Do this` step.

#### Scenario: Every product alert rule has a non-empty Do this step
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0 and every alert rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` and every row of `## Alerting` in `k8s/README.md` has a non-empty `Do this` step

### Requirement: A missing Do this row fails the test
The alert table check SHALL fail and name the alert rule when an alert rule has no row or has an empty `Do this` cell.

#### Scenario: An alert rule has no Do this step
- **WHEN** the alert table check runs with an alert rule missing from the tables or mapped to a row with an empty `Do this` cell
- **THEN** the check fails and the failure names that alert rule

### Requirement: The recording group records the pending work
The group `roadmap-service-recording` SHALL hold the rule `devops_cli:roadmap_pending_work:sum`, which records `sum(argo_workflows_gauge{phase="Pending"})` with no label. The rule has no job selector, because the controller of the Workflows serves the gauge.

#### Scenario: Two phases record one pending work series
- **WHEN** the promtool case of the group gives `argo_workflows_gauge{phase="Pending"}` the value 2 and `argo_workflows_gauge{phase="Running"}` the value 1
- **THEN** `devops_cli:roadmap_pending_work:sum` has one sample with no label and the value 2

### Requirement: The person cause inflow alert is a rule of the product file
The group `roadmap-person-cause` of `serverFiles.devops_cli_alerting_rules.yml` SHALL hold the alert `RoadmapPersonCauseInflowHigh`, which fires with the severity `warning` and no wait when `sum(increase(devops_cli_roadmap_person_cause_inflow_total{job=~"roadmap-service|roadmap-.+"}[24h]))` is above 24. No `PrometheusRule` object SHALL hold it.

#### Scenario: 25 items in 24 hours
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with 25 items in 24 hours
- **THEN** the alert fires, and it stays quiet at 24 items and for a series of `job="devops-cli"`

#### Scenario: A row pod
- **WHEN** the promtool case holds a series of `job="roadmap-refine"` with 48 items in 24 hours
- **THEN** the alert fires

### Requirement: Project brain dashboard and Valkey series allowlist
`k8s/devops/dashboards/project-brain.json` SHALL define uid `devops-project-brain` (`Roadmap / Project Brain`) in ConfigMap `grafana-project-brain-dashboard`, pass Grafana lint and `tests/telemetry/test_telemetry_instruments.py` via `_PURE_DEVOPS_CLI_DASHBOARDS` and `_VALKEY_SERIES_DASHBOARDS`, and be linked from `k8s/devops/dashboards/roadmap-pipeline.json`.

#### Scenario: Dashboard lint, kustomize render, and instrument checks pass
- **WHEN** `kubectl kustomize k8s/devops/dashboards`, `devops grafana dashboards lint`, and `pytest tests/grafana/test_grafana_dashboards.py tests/telemetry/test_telemetry_instruments.py` run
- **THEN** All checks exit 0 with zero errors and render ConfigMap `grafana-project-brain-dashboard` containing `project-brain.json`

### Requirement: Project brain Prometheus alert group and runbook rows
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL include group `project-brain` with `BrainTaskLate`, `BrainTaskFailing`, `BrainValkeyFallback`, `BrainSyncLagHigh`, `BrainCapRefusals`, `BrainMcpDown`, `BrainBytesNearBudget`, `BrainProposalBacklog`, `BrainConflictsGrowing` and `BrainSearchDegraded`, verified by `tests/fixtures/prometheus_rules/project_brain_tests.yaml` and documented in `k8s/README.md`.

#### Scenario: Alert rules and runbook table validate cleanly
- **WHEN** `pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** all alerting table, case-budget, and promtool rule checks pass for all ten project brain alerts, each new alert has a case that fires it and a case that keeps it quiet, and `k8s/README.md` holds one runbook row for each of the ten alerts

#### Scenario: One alert watches one Deployment
- **WHEN** a test reads the expression of `BrainMcpDown` and of `McpServerUnavailable`
- **THEN** the first names only Deployment `brain-mcp` and the second names only `mcp-server`

### Requirement: The BrainTaskLate text names the last start or success
The summary and the description of `BrainTaskLate` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL say that the task has not started or succeeded within 26 hours.

#### Scenario: The promtool case reads the text
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the promtool case of `BrainTaskLate` holds the summary and the description that name the last start or success

### Requirement: The brain dashboard panel names the last start or success
The title and the description of the panel that shows the elapsed time of `devops_cli_brain_task_last_success_timestamp_seconds` in `k8s/devops/dashboards/project-brain.json` SHALL say that the value is the time since the last start or success.

#### Scenario: The panel text matches the gauge
- **WHEN** a task has not succeeded and the gauge holds the process start time
- **THEN** the title and the description of the panel do not claim that the value is the time since the last success

### Requirement: Every product rule expression names only served series
The monitoring tests SHALL run `_unserved` over each expression of each group of each product rule file.

#### Scenario: The product rules on main
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_each_product_rule_expression_names_only_served_series` runs over the product rule files of main
- **THEN** the command exits 0 and no expression of a product rule group selects a series that `SERVED_SERIES` does not hold.

### Requirement: The check reports a rule that selects an unlisted series
The check SHALL report each expression that selects a series which `SERVED_SERIES` does not hold.

#### Scenario: A rule names a series that nothing serves
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_the_rule_check_reports_an_unlisted_series` runs with one group whose rule has an expression selecting an unlisted series
- **THEN** the command exits 0 and `_unserved_in_rules` returns one entry that names the expression and the unlisted series.

### Requirement: Each recorded product series is served
The monitoring tests SHALL hold in `SERVED_SERIES` each `record` name of every group of each product rule file.

#### Scenario: The recorded series of the product groups
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k test_each_recorded_product_series_is_served` runs over the product rule files of main
- **THEN** the command exits 0 and every `record` name in the product rule files is present in `SERVED_SERIES`.

### Requirement: Sloth renders the SLO rule groups
`devops_cli.prometheus.slo_render` SHALL invoke `sloth generate --default-slo-period 28d` over `k8s/devops/monitoring/slos/` via `run_subprocess` and splice the 12 `sloth-slo-*` groups into `k8s/devops/monitoring/prometheus-rules-values.yaml`. The manual pre-commit hook `sloth-render` SHALL fail on drift.

#### Scenario: Rendered rules match committed values
- **WHEN** `uv run pre-commit run sloth-render --hook-stage manual --all-files` runs
- **THEN** the hook exits 0 and `k8s/devops/monitoring/prometheus-rules-values.yaml` holds the 12 `sloth-slo-*` groups rendered by `sloth generate`

#### Scenario: Missing sloth binary reports devtools image
- **WHEN** `resolve_sloth_binary` runs without `sloth` on `PATH`
- **THEN** it raises `ConfigurationError` naming `sloth` and `ghcr.io/dan-petty/devtools`

### Requirement: Project brain task-age stat uses range lookback
Panel `Task time since last start or success` (`id=2`) in `k8s/devops/dashboards/project-brain.json` SHALL wrap `devops_cli_brain_task_last_success_timestamp_seconds` in `last_over_time(...[$__range])` so scheduled `roadmap-brain` task ages stay populated between runs.

#### Scenario: Dashboard lint and live Prometheus lookup succeed
- **WHEN** `uv run devops grafana dashboards lint --live k8s/devops/dashboards/project-brain.json` and `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py tests/telemetry/test_telemetry_instruments.py` run
- **THEN** both commands exit 0 with zero errors and zero warnings for `project-brain.json`

### Requirement: Project brain audit logs pre-filter before JSON parsing
Panel `Brain audit logs` (`id=27`) in `k8s/devops/dashboards/project-brain.json` SHALL apply the Loki line filter `|= "devops_cli.roadmap.brain"` before `| json | logger="devops_cli.roadmap.brain"`.

#### Scenario: Dashboard lint and kustomize render pass with the pre-filtered Loki query
- **WHEN** `kubectl kustomize k8s/devops/dashboards` and `uv run devops grafana dashboards lint k8s/devops/dashboards/project-brain.json` run
- **THEN** both commands exit 0 with zero errors and render `project-brain.json` into ConfigMap `grafana-project-brain-dashboard`

### Requirement: Runner jobs SLI returns zero with no completed Job
The `runner-jobs-duration` SLI SHALL return a sample of the value 0 when no runner Job completed in the window of its query.

#### Scenario: No runner Job completed in the window
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of the `runner-jobs-duration` SLI with no `kube_job_status_start_time` and no `kube_job_status_completion_time` series
- **THEN** the command exits 0 and the case holds the `slo:sli_error:ratio_rate5m` sample with the value 0

### Requirement: Runner jobs recordings have a sample with no completed Job
The recordings of the `runner-jobs-duration` SLO SHALL hold a sample at every evaluation of the recording rules when no runner Job completed in the window.

#### Scenario: Recordings with no completed runner Job
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of the `runner-jobs-duration` recordings with no `kube_job_status_start_time` and no `kube_job_status_completion_time` series
- **THEN** the command exits 0 and the case holds a sample for `slo:sli_error:ratio_rate5m` and a sample with the value 0 for `slo:sli_error:ratio_rate4w`, and no `RunnerJobsDuration` alert fires

### Requirement: SLO 2 text states the zero ratio of a window with no completed Job
The SLO 2 row of the Service levels table of `k8s/README.md` and the sentence under that table SHALL state that the denominator is one and the error ratio is 0 when no runner Job completed in the window.

#### Scenario: The SLO 2 text matches the SLI
- **WHEN** no runner Job completed in the window and the SLI holds the error ratio of 0
- **THEN** the SLO 2 row and the sentence under the Service levels table do not claim that the ratio holds only the runner Jobs that ended

### Requirement: Gateway SLOs count no health check
Each selector of the Sloth specs of SLO 3 and SLO 4 SHALL leave out the series whose `api_key_alias`
is `litellm-internal-health-check`. No caller makes these requests.

#### Scenario: Health checks do not hide a failing gateway
- **WHEN** caller requests fail or end at 60 s or later above the objective, and many health checks
  end well
- **THEN** the burn rate alerts of the SLO fire

### Requirement: The period record of an SLO counts events
The renderer SHALL record `slo:sli_error:ratio_rate4w` of each Sloth SLO as the error events of the
period over the events of the period. A 5-minute window with no event SHALL NOT change it.

#### Scenario: An idle window leaves the ratio a number
- **WHEN** the callers of the gateway send no request for 30 minutes, and then send requests again
- **THEN** the 4-week error ratio of SLO 3 and SLO 4 is a number

### Requirement: The review facts of the gateway SLOs count no health check
The facts of the project review for SLO 3 and SLO 4 SHALL leave out the series whose
`api_key_alias` is `litellm-internal-health-check`, as the Sloth specs of the two SLOs do.

#### Scenario: One value for each SLO
- **WHEN** the project review reads SLO 3 and SLO 4
- **THEN** each selector of the two facts holds the matcher of the health checks

### Requirement: Old runner Jobs are excluded from each SLI window

The `runner-jobs-duration` SLI SHALL compare the value of `kube_job_status_completion_time` with `time() - {{.window}}` in `error_query`, so a window counts a runner Job as an error event only when the Job ended at or after the start of that window.

#### Scenario: A slow runner Job that ended 7 hours ago fires no page alert

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml` with one slow runner Job that ended 7 hours before evaluation and whose series still exists
- **THEN** the command exits 0 and the case shows no `RunnerJobsDuration` page alert at evaluation time

### Requirement: Slow runner Jobs that ended in the last 30 minutes fire the page alert

The `runner-jobs-duration` SLI SHALL count slow runner Jobs that ended in the last 30 minutes as error events in the windows that hold them, so the `RunnerJobsDuration` page alert fires when more than 56 % of the runner Jobs that ended in the last 30 minutes, and of those that ended in the last 6 hours, are slow.

#### Scenario: Slow runner Jobs that ended in the last 30 minutes

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml` where each runner Job is slow and ended in the last 30 minutes
- **THEN** the command exits 0 and the case shows the `RunnerJobsDuration` page alert fires

### Requirement: Total query excludes old runner Jobs

The `total_query` of the `runner-jobs-duration` SLI SHALL compare the value of `kube_job_status_completion_time` with `time() - {{.window}}` and keep its `> 0` guard, so the denominator counts only runner Jobs that ended at or after the start of the window.

#### Scenario: One old and one recent slow Job keep the 1 h ratio at 1

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml` with one slow runner Job that ended 7 hours before evaluation and one slow runner Job that ended 500 s before evaluation
- **THEN** the command exits 0 and the case records `slo:sli_error:ratio_rate1h` with the value 1 and `slo:sli_error:ratio_rate5m` with the value 0, so the old Job is in neither count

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

### Requirement: BrainTaskLate reads a batch series and an absent series per task
`BrainTaskLate` SHALL evaluate `time() - max by (task) (max_over_time(devops_cli_brain_task_last_success_timestamp_seconds{job="roadmap-brain"}[30h])) > 93600`, and the knowledge base SHALL also hold one `absent_over_time(devops_cli_brain_task_last_success_timestamp_seconds{job="roadmap-brain",task="<task>"}[30h])` rule for each of the 6 daily tasks (`repair`, `proposals`, `consolidate`, `evaluate`, `review` and `daily`).

#### Scenario: A plan run keeps BrainTaskLate quiet
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the `BrainTaskLate` case that feeds one `planned` sample a day
- **THEN** `BrainTaskLate` alerts are quiet, while a sample missing for 27 hours fires `BrainTaskLate` and a task with no sample for 30 hours fires its absent rule

### Requirement: BrainTaskFailing accepts a planned run
The selector and the text of `BrainTaskFailing` SHALL accept the results `ok`, `partial` and `planned`.

#### Scenario: The promtool case of a planned sample
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the `BrainTaskFailing` case with a `planned` sample
- **THEN** `BrainTaskFailing` is quiet for `ok`, `partial` and `planned`, and fires for `tempfail`, and the text names `ok`, `partial` or `planned`

### Requirement: BrainCapRefusals fires on a cap refusal
The alert `BrainCapRefusals` SHALL fire on `increase(devops_cli_brain_proposals_total{job="roadmap-brain",outcome="refused_cap"}[1d]) > 0` in mode `plan` and in mode `on`, and the `k8s/README.md` runbook row SHALL name the cap, the check and the fix.

#### Scenario: The promtool case of a cap refusal
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the `BrainCapRefusals` case with one `refused_cap` sample
- **THEN** `BrainCapRefusals` fires for `refused_cap` and is quiet for `accepted` and `planned_accept`, and the runbook row names the cause and the fix

### Requirement: SLO 6 counts the failures that the Gateway answers
The error events of the `brain-mcp-availability` SLO SHALL include each 5xx answer that agentgateway makes for the backend `brain-mcp`, that is an answer with a `reason` other than `Upstream`.

#### Scenario: The Gateway has no healthy backend
- **WHEN** promtool evaluates the rules with as many `NoHealthyBackend` answers with status 503 as answered read calls
- **THEN** the ticket alert `BrainMcpAvailability` fires

#### Scenario: Answers that do not count
- **WHEN** promtool evaluates the rules with 5xx answers of the reason `Upstream`, answers with status 429 of the reason `RateLimit`, and `NoHealthyBackend` answers of another backend
- **THEN** no alert fires

### Requirement: Gateway SLO error count leaves out key-limit refusals

The `error_query` of the Sloth spec `k8s/devops/monitoring/slos/llm-gateway-requests.yaml` SHALL
subtract the failed requests with `exception_class="HTTPException"` and `exception_status="429"`
from its error count, but not those of the pass-through route `/v1/systemone`, where LiteLLM writes
a provider error with the same labels. Every other failed request SHALL stay in the count, including
a 429 with a provider class, a 5xx and a 499.

#### Scenario: Only key-limit refusals fire no alert

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
  runs the promtool case of `tests/fixtures/prometheus_rules/slo_llm_gateway_requests_tests.yaml`
  with `litellm_proxy_failed_requests_metric_total` series that have only
  `exception_class="HTTPException"` and `exception_status="429"`
- **THEN** the command exits 0 and the case has no `LlmGatewayRequests` alert

#### Scenario: A provider 429 fires the alert

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
  runs the promtool case with 1 failed request per minute among 10 with
  `exception_class="Ollama.APIConnectionError"` and `exception_status="429"`
- **THEN** the command exits 0 and the case has the page and ticket `LlmGatewayRequests` alerts

#### Scenario: A provider 429 on the pass-through route fires the alert

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
  runs the promtool case with 1 failed request per minute among 10 with
  `exception_class="HTTPException"`, `exception_status="429"` and `route="/v1/systemone"`
- **THEN** the command exits 0 and the case has the page and ticket `LlmGatewayRequests` alerts

#### Scenario: 5xx and 499 failures fire the alert

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
  runs the promtool cases with failed requests that have `exception_status` `500` and `499`, one
  status in each case
- **THEN** the command exits 0 and each case has the `LlmGatewayRequests` alerts

### Requirement: Gateway SLO total count leaves out key-limit refusals

The `total_query` of the Sloth spec `k8s/devops/monitoring/slos/llm-gateway-requests.yaml` SHALL
subtract the same key-limit refusal count from its total of requests, so that a refused request is
no valid event and the error ratio does not exceed 1 when valid events exist.

#### Scenario: Key-limit refusals do not count in the ratio denominator

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
  runs the promtool case with 5 key-limit refusals and 1 provider 429 error per minute among 10
  requests per minute
- **THEN** the command exits 0 and `slo:sli_error:ratio_rate1h` has the value 0.2, below 1, which
  leaves out the 5 refusals from both the error and total counts

### Requirement: The gateway SLO rules match the Sloth render

The `sloth-slo-*` groups of `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL match the
output of `sloth generate` for the edited spec, and the manual hook `sloth-render` SHALL report no
drift.

#### Scenario: The Sloth render hook reports no drift

- **WHEN** `uv run pre-commit run sloth-render --hook-stage manual --all-files` runs
- **THEN** the hook exits 0 and `k8s/devops/monitoring/prometheus-rules-values.yaml` has no diff

### Requirement: The LlmGatewayRequests rows name the excluded key-limit refusals

The `LlmGatewayRequests` rows of the Alerting table and the SLO 3 row of the Service levels table
in `k8s/README.md` SHALL name the excluded key-limit refusals with
`exception_class="HTTPException"` and `exception_status="429"`.

#### Scenario: The README alert table states what the SLO leaves out

- **WHEN** `rg -n 'LlmGatewayRequests' k8s/README.md` runs
- **THEN** the output holds rows that name `HTTPException` and `429` as excluded from the SLO

### Requirement: SLO 6 counts no mistake of a client
The error events of the `brain-mcp-availability` SLO SHALL include the read calls with the outcome `unavailable` or `error`, and SHALL NOT include a call with the outcome `missing` or `refused`. Each read call SHALL be a valid event.

#### Scenario: Wrong ids and wrong arguments
- **WHEN** promtool evaluates the rules with half of the read calls as `missing` or `refused`
- **THEN** no alert fires

#### Scenario: An outage between wrong ids
- **WHEN** promtool evaluates the rules with 19 calls as `missing` for each call as `error`
- **THEN** the ticket alert `BrainMcpAvailability` fires
