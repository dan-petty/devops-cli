# Tasks

## 1. The row pod counters become instruments

- [ ] 1.1 In `tests/telemetry/test_row_pod_series.py`, add the failing tests
  `test_stage_row_sends_its_counter`, `test_fix_checks_row_sends_its_counter`,
  `test_implement_row_sends_its_four_counters` and `test_the_seven_counters_leave_service_series_names`:
  each runs the row pod entry (a sweep pod through `run_due_jobs` or the row function) with a
  fake OTLP exporter and asserts the `emit` call, its labels, and that no series of
  `GLOBAL_METRICS` grows for them.
  - Verification: `$ uv run pytest tests/telemetry/test_row_pod_series.py -q`
- [ ] 1.2 Declare the seven counters of the design in `INSTRUMENTS`
  (`src/devops_cli/telemetry/instruments.py`) with unit `1` and a description that names their
  labels, and remove the seven names from `SERVICE_SERIES_NAMES`.
  - Verification: `$ uv run pytest tests/telemetry/test_telemetry_instruments.py -q`
- [ ] 1.3 Replace the `GLOBAL_METRICS.increment_counter` writes by `emit` in
  `src/devops_cli/roadmap/stage/stage_submit.py` (`_count`), `roadmap/fix_checks_row.py`
  (`_count`), `roadmap/implement/implement_submit.py` (`_emit_implement_metrics`) and
  `src/devops_cli/roadmap/run.py` (`_count_job`), with the labels that the design names.
  - Verification: `$ uv run pytest tests/roadmap tests/telemetry/test_row_pod_series.py -q`
- [ ] 1.4 Prime the bounded label sets of each moved counter in the pod that counts it, with
  `prime_counter` and the sets of the design: move `_SERVICE_JOB_SERIES`, `_STAGE_JOB_SERIES` and
  `_FIX_CHECKS_JOB_ACTIONS` out of `src/devops_cli/server/counter_series.py` into a module of
  `src/devops_cli/roadmap/` that the row pods import, and prime for the repositories that the pod
  runs (`roadmap sweep --repo` names one; a sweep of all repositories names each of
  `service.repos`).
  - Verification: `$ uv run pytest tests/telemetry/test_row_pod_series.py tests/telemetry/test_service_counter_series.py -q`

## 2. The row pod gauges become instruments

- [ ] 2.1 In `tests/telemetry/test_row_pod_series.py`, add the failing tests
  `test_ledger_sends_the_suspended_and_retry_gauges`,
  `test_implement_row_sends_consecutive_failures` and
  `test_metrics_pod_sends_the_delivery_failure_gauge`, and the assertion that the four names are
  absent from `SERVICE_SERIES_NAMES`.
  - Verification: `$ uv run pytest tests/telemetry/test_row_pod_series.py -q`
- [ ] 2.2 Declare the four gauges of the design in `INSTRUMENTS`
  (`src/devops_cli/telemetry/instruments.py`) with unit `1` and their labels in the description,
  and remove their names from `SERVICE_SERIES_NAMES`.
  - Verification: `$ uv run pytest tests/telemetry/test_telemetry_instruments.py -q`
- [ ] 2.3 Replace the `GLOBAL_METRICS.set_gauge` writes by `emit` in
  `src/devops_cli/roadmap/run.py` (`FailureLedger._set_gauges`),
  `src/devops_cli/roadmap/implement/consecutive_failures.py` and
  `src/devops_cli/github/hook_deliveries.py` (`_set_gauge`).
  - Verification: `$ uv run pytest tests/roadmap tests/telemetry/test_row_pod_series.py -q`

## 3. The job counter counts the row with no lane

- [ ] 3.1 Add the failing test `test_a_row_counts_its_job_with_no_lane` in
  `tests/telemetry/test_row_pod_series.py`: a sweep pod runs a row through `run_due_jobs` with no
  `lane` argument and the job counter gains 1 with the labels `repo`, `row`, `result`, `severity`,
  `class` and no `lane`. Add `test_a_row_counts_its_severity_beside_its_result` for the class and
  severity of a failure (`example/app`, row `metrics`, `GitNetworkError`).
  - Verification: `$ uv run pytest tests/telemetry/test_row_pod_series.py -q`
- [ ] 3.2 Drop the `lane` parameter of `_count_job` and the guard `if lane is not None` in
  `src/devops_cli/roadmap/run.py`, drop the `lane` label from the counter, and keep the count for
  every outcome (`success`, `error`, `stopped`, `held`).
  - Verification: `$ uv run pytest tests/roadmap tests/telemetry/test_row_pod_series.py -q`

## 4. The Service primes only its own counters

- [ ] 4.1 In `tests/server/test_counter_series.py` and
  `tests/telemetry/test_service_counter_series.py`, change the tests to assert that
  `prime_service_counters` creates the zero series of `devops_cli_service_webhook_deliveries_total`,
  `devops_cli_service_triggers_total` and `devops_cli_service_budget_holds_total` only, and takes
  no `lanes` argument.
  - Verification: `$ uv run pytest tests/server/test_counter_series.py tests/telemetry/test_service_counter_series.py -q`
- [ ] 4.2 Remove from `src/devops_cli/server/counter_series.py` the six prime blocks of the moved
  counters and the removed ones, the `lanes` parameter, the `lane_rows` local and the import of the
  moved tuples; change the call at `src/devops_cli/server/service.py:569` to pass no `lanes`.
  - Verification: `$ uv run pytest tests/server/test_counter_series.py tests/telemetry/test_service_counter_series.py tests/telemetry/test_sigterm_export.py -q`

## 5. The guard test holds the line

- [ ] 5.1 Write the guard cases of `tests/telemetry/test_row_pod_series.py`. The `ast` walk reads
  each `*.py` file below `src/devops_cli/roadmap/` and `src/devops_cli/github/`, with no list of
  modules, and collects each `GLOBAL_METRICS` write. It fails on a name that is not in
  `SERVICE_SERIES_NAMES` and on a first argument that is no constant. The case also asserts that
  the walk found a write in `roadmap/shared_state.py` and one in `roadmap/job_launcher.py`. A
  second case asserts that the 8 names of `SERVICE_SERIES_NAMES` are each written by a module of
  the Service process. A third case feeds a synthetic module that writes
  `GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_IMPLEMENT_TOKENS, 1)` and asserts that the
  failure names the file, the line and the series.
  - Verification: `$ uv run pytest tests/telemetry/test_row_pod_series.py -q`

## 6. The series without a writer go, with their alerts and panels

- [ ] 6.1 Remove the 8 removed series of the design from
  `src/devops_cli/config/constants.py`, `SERVICE_SERIES_NAMES` and `INSTRUMENTS`
  (`src/devops_cli/telemetry/instruments.py`), and delete their writers: the `GLOBAL_METRICS` calls
  of `RoundPause` in `src/devops_cli/server/service.py`, the gauge write of
  `cleanup_absent_repositories` in `src/devops_cli/roadmap/sweep.py`, and the docstring bullet that
  names it.
  - Verification: `$ uv run pytest tests/server/test_server_service.py tests/github/test_service_limits.py tests/github/test_github_app_identity.py -q`
- [ ] 6.2 Remove the rules `RoadmapServiceIdentityRefused`, `RoadmapServiceRoundsFailing` and
  `ValkeyRoadmapSentinelMissing` from `k8s/devops/monitoring/prometheus-rules-values.yaml`, and
  their promtool cases and rule-name assertions from
  `tests/fixtures/prometheus_rules/` and `tests/prometheus/test_k8s_monitoring_alerting.py`.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -q`
- [ ] 6.3 Remove the 6 panels of the removed series from
  `k8s/devops/dashboards/roadmap-service-telemetry.json`, and their cases from
  `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`.
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-service-telemetry.json && uv run pytest tests/prometheus/test_dashboard_queries.py tests/grafana/test_grafana_dashboards.py -q`

## 7. Alerts and recording rules read the pods that send the series

- [ ] 7.1 In `k8s/devops/monitoring/prometheus-rules-values.yaml`, rename the recorded series to
  `repo_row:devops_cli_service_jobs_total:increase1h` with the selector
  `job=~"roadmap-sweep|roadmap-metrics"` and `sum by (repo, row, result)`, and select
  `job="roadmap-sweep"` in `RoadmapFixChecksJobWithoutResult`,
  `RoadmapServiceImplementConsecutiveFailures` and `RoadmapProviderKeySpendLimit`, and
  `job="roadmap-metrics"` in `RoadmapServiceWebhookDeliveriesFailed`.
  - Verification: `$ promtool check rules k8s/devops/monitoring/prometheus-rules-values.yaml`
- [ ] 7.2 Read each gauge of a short-lived pod with the value of the newest pod: the recorded series
  `repo_row_class:devops_cli_service_job_suspended:max` selects `job="roadmap-sweep"`, and the
  recording rule and the expressions of `RoadmapServiceRowSuspended`,
  `RoadmapProviderKeySpendLimit`, `RoadmapServiceImplementConsecutiveFailures` and
  `RoadmapServiceWebhookDeliveriesFailed` use the expression of the design
  (`max_over_time(timestamp(<gauge>)[1h:1m])` compared with the group maximum).
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -q`
- [ ] 7.3 Add the promtool cases to `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`
  and its recording case file: one case for each of the six alerts above with the job label of the
  pods that send its series, and one case where a later pod sends a gauge reset to 0 and the
  expression returns 0 while `max by (...) (last_over_time(...[1h]))` returns 1.
  - Verification: `$ promtool test rules tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`
- [ ] 7.4 Assert that `RoadmapServiceGitHubThrottled` keeps its expression, its selector
  `job=~"roadmap-service|roadmap-stage"` and its `for: 10m`, and that its promtool cases pass
  unchanged: the requirement `A low GitHub budget warns` carries the throttle half of the removed
  requirement, and the issue changes no budget alert.
  - Verification: `$ promtool test rules tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`

- [ ] 7.5 Update the panel queries of `k8s/devops/dashboards/roadmap-service-telemetry.json` and
  `k8s/devops/dashboards/devops-cli.json` that read these series: drop `lane` from the grouping,
  set the job of the pods that send the series where a panel hardcodes the matcher
  (`job="roadmap-sweep"` for the sweep pod gauges and `job=~"roadmap-sweep|roadmap-metrics"` for the
  job counter), read a gauge with the newest pod, and mirror each query in
  `tests/fixtures/dashboard_queries/`.
  - Verification: `$ uv run pytest tests/prometheus/test_dashboard_queries.py tests/grafana/test_grafana_dashboards.py -q`

## 8. The SLO records of the rows read the row pods

- [ ] 8.1 Change the 11 queries and their `base` of
  `src/devops_cli/roadmap/project_review/catalog.yaml` and the templates of
  `src/devops_cli/roadmap/project_review/sre_signals.py` that select
  `job="roadmap-service", container="service"` for `devops_cli_service_jobs_total`,
  `devops_cli_service_stage_jobs_total` and `devops_cli_roadmap_row_seconds` to
  `job=~"roadmap-sweep|roadmap-metrics"` and drop the `container="service"` matcher, and update
  their expected queries in the tests of `tests/roadmap/project_review/`.
  - Verification: `$ uv run pytest tests/roadmap/project_review -q`

## 9. The documents follow the series

- [ ] 9.1 Update the text of the generator `src/devops_cli/docs/generator.py` that describes the
  Service counters and the alert table, and regenerate `docs/TELEMETRY.md`.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
- [ ] 9.2 Remove the rows of `RoadmapServiceIdentityRefused`, `RoadmapServiceRoundsFailing` and
  `ValkeyRoadmapSentinelMissing` from `k8s/README.md:341`, and the alert list and sentences of
  `docs/CLUSTER.md` (Roadmap service section) and `docs/TELEMETRY.md` that name them or the
  removed series.
  - Verification: `$ uv run pre-commit run docs-check --all-files --hook-stage manual`

## Workflow follow-up

- Pending an agent: run `devops prometheus query 'max(max_over_time(devops_cli_service_stage_jobs_total{job="roadmap-sweep"}[24h]))'` and `devops prometheus query 'max(max_over_time(devops_cli_service_fix_checks_jobs_total{job="roadmap-sweep"}[24h]))'` after the release, and post in one comment on #11126 the two values and the resolution time of the query (earliest start after the release, latest start within 24 hours after it).
- Pending a person: merge the pull request that carries this change, and say in it whether the two critical alerts that go (`RoadmapServiceIdentityRefused`, `ValkeyRoadmapSentinelMissing`) may stay off until a follow-up issue reconnects the halt and sentinel checks to the row pods (only a person merges pull requests, `SECURITY.md` Agent Steps).
- Reconnect the halt check and the sentinel check in the row pods and restore the two critical
  alerts: file a follow-up issue for #11126 when the pull request opens; no issue tracks it at
  planning time.
