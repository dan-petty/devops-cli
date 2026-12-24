# Tasks

## 1. The seven counters go out over OTLP

- [x] 1.1 Write one failing test for the counter of the row `stage`, one for the fix-checks counter of
  the row `watch` and one for the four counters of the row `implement`. Each is in the test file of its
  writer, which holds the fake cluster. Each test runs the writer with the collector of the instrument
  tests (`otlp`) and `KUBERNETES_SERVICE_HOST` set, and asserts the 0, the count, the labels and that
  `GLOBAL_METRICS` holds no series of the name. In the new file
  `tests/telemetry/test_row_pod_series.py`, add `test_a_row_sends_a_zero_sample_of_its_label_set` (0,
  then 1, one series, with `KUBERNETES_SERVICE_HOST` set) and `test_a_workstation_sends_no_zero_sample`.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_row_pod_series.py -q && uv run pytest -n 4 -k sends_zero tests/roadmap/stage/test_roadmap_stage_submit.py tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/implement/test_roadmap_implement_submit.py -q`
- [x] 1.2 Declare the 7 counters in `INSTRUMENTS` (`src/devops_cli/telemetry/instruments.py`) with unit
  `1` and a description that names their labels. Remove the 7 names from `SERVICE_SERIES_NAMES`.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py -q`
- [x] 1.3 Add `emit_primed` to `instruments.py`: in a cluster pod it calls `prime_counter` with the one
  label set, and then it calls `emit`. Use it in `_count_command` (`main.py`), `_count_job`
  (`roadmap/run.py`), `_count` of `roadmap/stage/stage_submit.py` and `roadmap/fix_checks_row.py`, and
  `_emit_implement_metrics` (`roadmap/implement/implement_submit.py`). Change the argument `metric` of
  `fix_checks_row.py`, and each field that gives it, to `Instrument | None`. In the 6 test files of
  `tests/roadmap/` below that read a counter from `GLOBAL_METRICS`, read it from the collector `otlp`.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_row_pod_series.py tests/telemetry/test_telemetry_instruments.py tests/roadmap/stage/test_roadmap_stage_submit.py tests/roadmap/stage/test_roadmap_stage_size.py tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_roadmap_status_rows.py tests/roadmap/implement/test_roadmap_implement_submit.py -q`

## 2. The job counter counts each row and each repository of a metrics run

- [x] 2.1 Make the file `tests/roadmap/test_roadmap_run_job_counts.py`, which 3 present specs name. Write
  the failing tests `test_a_row_counts_its_severity_beside_its_result` and
  `test_a_row_that_a_shared_state_outage_ends_counts_as_held_and_not_as_error` with `run_due_jobs`. In
  `tests/roadmap/test_roadmap_sweep.py`, write the failing test
  `test_the_metrics_run_counts_each_repository`: `run_metrics_sweep` gets a collection that raises
  `GitNetworkError` for the first of two repositories. It counts `error`, `handled_error` and `network`
  for the first and `success` for the second, and `failed` of the result still names the first.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_job_counts.py tests/roadmap/test_roadmap_sweep.py -q`
- [x] 2.2 Remove the argument, the label and the guard `lane` of `_count_job` in
  `src/devops_cli/roadmap/run.py`. Change `tests/roadmap/test_roadmap_status_rows.py`, which reads the
  label.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_job_counts.py tests/roadmap/test_roadmap_status_rows.py -q`
- [x] 2.3 In `run_metrics_sweep` (`src/devops_cli/roadmap/sweep.py`), count each repository with
  `_count_job` inside its `keep_going` block, and raise an error again after its count.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_sweep.py -q`

## 3. The four gauges go out over OTLP, and a new pod sends the reset

- [x] 3.1 Write the failing tests of the resets with a second writer that has empty memory: two
  `FailureLedger` objects on one fake store in `tests/roadmap/test_roadmap_run_failure_ledger.py` (a
  success, and a failure of another class), and two reads of `report_delivery_failures` with a new
  process state between them in `tests/github/test_hook_deliveries.py` (code 403 at 8, then `none` at
  0). In `tests/telemetry/test_row_pod_series.py`, write one failing test for the two gauges of the
  ledger and one for the consecutive failures, each with its labels.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_failure_ledger.py tests/github/test_hook_deliveries.py tests/telemetry/test_row_pod_series.py -q`
- [x] 3.2 Declare the 4 gauges in `INSTRUMENTS`, remove their names from `SERVICE_SERIES_NAMES`, and send
  them with `emit` in `roadmap/run.py` (`_set_gauges`), `roadmap/implement/consecutive_failures.py` (4
  writes) and `github/hook_deliveries.py` (`_set_gauge`). In the 5 test files of `tests/roadmap/` and
  `tests/github/` below, read the gauges from the collector `otlp`.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py tests/roadmap/test_roadmap_ledger_retry_after.py tests/roadmap/test_roadmap_run_metrics.py tests/roadmap/test_roadmap_status_rows.py tests/github/test_service_limits.py -q`
- [x] 3.3 In `FailureLedger`, read the entry in `succeeded` before `clear_failure_entry`, and give the
  class of the old entry to `_report_locked` in `succeeded` and in `failed`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_failure_ledger.py tests/roadmap/test_roadmap_ledger_retry_after.py -q`
- [x] 3.4 In `report_delivery_failures`, send each code that the read finds, or 0 with the code `none` when
  it finds none. Delete `_set_codes`. Keep its reset function for `_read_at` and `_listings`, with the name
  `reset_delivery_reads` in `__all__`, `tests/conftest.py` and `tests/github/test_hook_deliveries.py`.
  - Verification: `$ ! git grep -n "set_codes" -- src tests && uv run pytest -n 4 tests/github/test_hook_deliveries.py -q`

## 4. The Service starts only its own counters, and the series with no writer go

- [x] 4.1 Change `tests/server/test_counter_series.py` and `tests/telemetry/test_service_counter_series.py`:
  `prime_service_counters` takes only the repositories, and it makes only the series of
  `devops_cli_service_triggers_total` and `devops_cli_service_budget_holds_total`. Delete the cases of
  the moved and the removed counters.
  - Verification: `$ uv run pytest -n 4 tests/server/test_counter_series.py tests/telemetry/test_service_counter_series.py -q`
- [x] 4.2 Remove from `src/devops_cli/server/counter_series.py` the 10 other prime blocks, the arguments
  `lanes` and `identity`, and the tuples `_SERVICE_JOB_ERROR_CLASSES`, `_SERVICE_JOB_SERIES`,
  `_STAGE_JOB_SERIES` and `_FIX_CHECKS_JOB_ACTIONS`. Change the call in `server/service.py`, and remove
  the two job counters from the assertion on `/metrics` in `tests/server/test_server_service.py`.
  - Verification: `$ uv run pytest -n 4 tests/server/test_counter_series.py tests/telemetry/test_service_counter_series.py tests/server/test_server_service.py -q`
- [x] 4.3 Remove the 9 `GLOBAL_METRICS` writes of `RoundPause` (`server/service.py`) and the write of
  `cleanup_absent_repositories` with its docstring line (`roadmap/sweep.py`). Delete the assertions on
  these series. Keep the halt, the hold and the log line. Keep the 8 constants and their names in
  `SERVICE_SERIES_NAMES` until task 7.5, because the rules and the panels still name them.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_shared_state.py tests/github/test_service_limits.py tests/github/test_github_app_identity.py tests/roadmap/test_absent_repo_cleanup.py -q`

## 5. Two tests hold the result

- [x] 5.1 Write the guard cases 1 and 3 of the design in `tests/telemetry/test_row_pod_series.py`.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_row_pod_series.py -q`
- [x] 5.2 Write `test_a_sweep_of_nine_repositories_stays_inside_the_series_budget`: with
  `KUBERNETES_SERVICE_HOST` set, count one success of each row of `SWEEP_ROWS` for 9 repositories with
  `run_due_jobs` and test runners, one stage Job, one fix-checks Job and one delivered implement Job.
  Count the series of the 11 names in the collector. Assert 149, and that 149 is at most 150.
  - Verification: `$ uv run pytest tests/telemetry/test_row_pod_series.py -k series_budget -q`

## 6. The rules read the pods that send the series

- [x] 6.1 Add the case file `tests/fixtures/prometheus_rules/roadmap_row_pods_tests.yaml` to
  `RULE_GROUP_TESTS` with the two groups `roadmap-service-recording` and `roadmap-service`. Give it raw
  series of `job="roadmap-sweep"` or `job="roadmap-metrics"`: a firing case and a quiet case of
  `job="devops-cli"` for each of the 5 alerts of the group `roadmap-service`, a gauge that a later pod
  resets to 0, a row that 4 pods report as suspended, and errors of the row `metrics` beside
  successes of the row `watch`. In `roadmap_service_webhooks_tests.yaml`, use `job="roadmap-metrics"`
  and add the cases with the code `none` and with two codes of two pods.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -q`
- [x] 6.2 Change the rules of the design table in `k8s/devops/monitoring/prometheus-rules-values.yaml`,
  with their comments, and the series of the present cases in `roadmap_service_tests.yaml` and
  `roadmap_service_recording_tests.yaml`. Make the range of the case on a pod change `anchored` (5, not
  5.03), and add its case of two sweep pods that each send 0 and 1 (2).
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -q`
- [x] 6.3 Remove `RoadmapServiceIdentityRefused`, `RoadmapServiceRoundsFailing` and
  `ValkeyRoadmapSentinelMissing` with their cases, and the names of the 8 series with no writer from
  `SERVED_SERIES`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -q`
- [x] 6.4 In `slo_roadmap_service_rounds_tests.yaml`, use `job="roadmap-sweep"` and add a quiet case with
  each run of `job="devops-cli"` in error, and a case of two sweep pods with successes and no error
  series that expects `slo:sli_error:ratio_rate1h` at 0. In
  `k8s/devops/monitoring/slos/roadmap-service-rounds.yaml`, add the job selector to the two queries and
  `or <total query> * 0` to the error query. Then render the Sloth groups.
  - Verification: `$ uv run pre-commit run sloth-render --all-files --hook-stage manual && uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -q`

## 7. The panels read the pods that send the series

- [x] 7.1 In `tests/fixtures/dashboard_queries/`, write failing cases of sweep pods with the samples 0 and N
  (`interval: 1m`) that expect N: panels 36, 37, 47 and 67 to 71 of `roadmap-service-telemetry`, panel 5
  of `roadmap-pipeline` and target C of panel 69 of `devops-cli`. For a rate, use `__interval: 59m`, which
  gives a window of 1 hour. The cases of panels 36 and 69 replace their present cases, and panel 36 gives
  372, 48 and 28 as in the spec.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py -q`
- [x] 7.2 In the three dashboards, make each of the 49 ranges of the 7 counters `anchored`, and change the
  `expr` of the present cases. Change the selector of target C of panel 69 in `devops-cli.json`. Group
  panel 36 by `row` and not by `lane`: the title is `Rounds: service rounds per hour by row and result`,
  the legend of A and B is `{{row}} {{result}}`, and the description names the row and result pairs.
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards/devops-cli.json && uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py -q`
- [x] 7.3 In `tests/grafana/test_grafana_dashboards.py`, write the failing test
  `test_the_repository_variables_read_a_series_of_each_sweep`: each variable of the product dashboards
  that reads a moved counter for the label `repo` also reads `devops_cli_roadmap_row_seconds`, in
  `definition` and in `query.query`. It must find `repo` and `insight_repo` of `roadmap-pipeline.json`.
  Then add that series to these two variables.
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json && uv run pytest tests/grafana/test_grafana_dashboards.py -k repository_variables -q`
- [x] 7.4 In `k8s/devops/dashboards/roadmap-service-telemetry.json`, remove the panels 41, 44, 902, 909 and
  910, and give panels 43, 54, 60 and 72 the newest-pod read. Change their cases.
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-service-telemetry.json && uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py -q`
- [x] 7.5 No rule and no panel names the 8 series with no writer now. Remove their constants from
  `config/constants.py`, their names from `SERVICE_SERIES_NAMES` and their last uses in
  `tests/telemetry/test_telemetry_instruments.py` and in the test of the Service row
  (`tests/grafana/test_grafana_dashboards.py`). Add the guard case 2 of the design.
  - Verification: `$ ! git grep -nE "METRIC_(JOB_SECONDS|ROUND_FAILURES|JOB_START_TIMESTAMP|IDENTITY_REFUSED|HALTED|SENTINEL_MISSING|CLOCK_SKEW_SECONDS)|CONST_ROADMAP_ABSENT_REPOSITORIES" -- src tests && uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py tests/telemetry/test_row_pod_series.py tests/grafana/test_grafana_dashboards.py tests/grafana/test_service_dashboard.py -q`

## 8. The review facts read the row pods

- [x] 8.1 In `tests/roadmap/project_review/test_review_catalog.py`, write failing cases of two sweep pods
  that each send 0 and 1: `prometheus.implement_failures` and `prometheus.stage_successes` give 2. Add a
  case of a row with only errors: `prometheus.service_rows_below_objective` gives the row at 0, and
  `prometheus.service_slo1` gives 0. In `tests/telemetry/test_row_pod_series.py`, write the failing test
  `test_each_range_of_a_row_pod_counter_is_anchored`, which reads each panel, fact and template. In
  `tests/roadmap/project_review/test_review_dispatch.py`, write the failing test
  `test_a_shipped_job_fact_with_no_event_reads_as_zero` with the shipped facts and three states: Jobs and
  no failure (`implement_failures` and `implement_jobs_failed` are `ok` 0), rounds and no Job
  (`implement_runner_jobs` is `ok` 0, `stage_jobs` is `ok` with no rows, `implement_failures` is
  `skipped`), and no round (each one is `skipped`).
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_catalog.py tests/roadmap/project_review/test_review_dispatch.py tests/telemetry/test_row_pod_series.py -q`
- [x] 8.2 Change the expected queries in `tests/roadmap/project_review/`. Then change the 10 facts of
  `catalog.yaml` that read `devops_cli_service_jobs_total` or `devops_cli_service_stage_jobs_total`,
  with their `base`, and the traffic, errors and saturation templates of `sre_signals.py`, to
  `job=~"roadmap-sweep|roadmap-metrics"` with no `container`. Make each range of the 7 counters in the 13
  facts and the 3 templates `anchored`. Add the zero fill to `prometheus.service_slo1` and
  `prometheus.service_rows_below_objective`. Change the `base` of `prometheus.implement_failures`,
  `prometheus.implement_runner_jobs` and `prometheus.stage_jobs` as the design table says, each with a
  `base_reason`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_catalog.py tests/roadmap/project_review/test_review_sre.py tests/roadmap/project_review/test_review_dispatch.py tests/telemetry/test_row_pod_series.py -q`
- [x] 8.3 In `tests/prometheus/test_k8s_monitoring_alerting.py`, write the failing test
  `test_an_event_count_query_counts_each_pod_once` with the shipped specs: each `increase()` range is
  `anchored`, each `last_over_time()` range is bare, and the rounds queries give 14 events and 1 failed
  event for 14 sweep pods that each send 0 and 1. In `tests/roadmap/project_review/test_review_sre.py`,
  write a failing test that each SLO query of `evaluate_sre` is `anchored`. Change the two expected queries
  of `tests/commands/test_roadmap_step_incident.py`. Then add `event_count_query` to
  `src/devops_cli/prometheus/slo_specs.py`, call it in `_render_sloth_query` (`sre.py`) and in
  `_EventReads.count` (`incident.py`), and correct the comment on the extrapolation in
  `_sloth_page_signal`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py tests/roadmap/project_review/test_review_sre.py tests/roadmap/test_roadmap_error_budget.py tests/commands/test_roadmap_step_incident.py -q`

## 9. The documents follow the series

- [x] 9.1 In `src/devops_cli/docs/generator.py`, change the text on the counters that start at zero, the
  zero sample of a cluster pod, the labels of `devops_cli_service_jobs_total` and the round failure
  counter. Add that a count from a short pod needs an `anchored` range. Then write `docs/TELEMETRY.md`
  again. In `docs/CLUSTER.md`, change the text on the job suspension, the recording group, the alert
  table and the section `valkey-roadmap`: it names the removed alerts, the removed gauges and the query
  of `devops_cli_service_halted`. Change also the text on the label `lane` (step 17), the check that
  selects each series with `job="roadmap-service"`, and the step on the suspension of the App
  installation, which points to `RoadmapServiceIdentityRefused`. In the item on the Sloth page alerts, say
  that the step counts with an `anchored` range. In `k8s/README.md`, change the SLO row, the alert table, the
  paragraph on the recording rules (the round failure counter) and the text on `--init-sentinel`, which
  points to the removed row `ValkeyRoadmapSentinelMissing`. In its section "Roadmap Service metrics", say
  that the row pods send their series over OTLP, and that `/metrics` holds only the series of the Service.
  - Verification: `$ uv run devops docs generate && uv run devops docs check && ! git grep -nE "devops_cli_service_(job_seconds_total|round_failures_total|job_start_timestamp_seconds|identity_refused_total|halted|shared_state_sentinel_missing|clock_skew_seconds)|roadmap_absent_repositories|RoadmapServiceIdentityRefused|RoadmapServiceRoundsFailing|ValkeyRoadmapSentinelMissing" -- docs/CLUSTER.md docs/TELEMETRY.md k8s/README.md && grep -A4 "^## Roadmap Service metrics" k8s/README.md | grep -q OTLP`
- [x] 9.2 At the end of the `Status History` of
  `docs/adr/0068-releases-of-the-roadmap-service-wait-for-the-store-sentinel.md`, add one line of the form
  `YYYY-MM-DD: Fact out of date: ... (#11126).` It says that the alert `ValkeyRoadmapSentinelMissing` went,
  and that no alert tells of a missing sentinel. The body does not change (`body-hash`). ADR 0069 names the
  alert only as a past event, so it does not change.
  - Verification: `$ grep -qE "^20[0-9]{2}-.*Fact out of date: .*ValkeyRoadmapSentinelMissing.*#11126" docs/adr/0068-*.md && uv run pytest -n 0 tests/invariants/test_adr_records.py -q`

## Workflow follow-up

- Pending an agent: 24 hours after the release, run
  `uv run devops prometheus query 'max(max_over_time(devops_cli_service_stage_jobs_total{job="roadmap-sweep"}[24h]))'`
  and the same query for `devops_cli_service_fix_checks_jobs_total`. Post the two values in one comment on
  the item. Each value must be above 0.
- Pending an agent: file one issue to do the halt check and the sentinel check in the row pods, with an
  alert for each one, and to delete `RoundPause`, which no module calls.
- Pending an agent: file one issue for `devops_cli_service_state_unkept`. No ledger of `src/` has a record
  file, so the gauge stays 0 and `RoadmapServiceStateUnkept` cannot fire.
- Pending an agent: file one issue for the series of the short pods that this change does not add: 320 of
  1,009 sweep pods held more than 150 series in 24 hours, and a metrics pod holds about 2,950.
- Pending an agent: file one issue for the queries of `catalog.yaml` and `sre_signals.py` that read
  `devops_cli_roadmap_row_seconds_bucket` and `devops_cli_roadmap_row_seconds_count`. Prometheus holds a
  native histogram and no series of these names.
- Pending an agent: file one issue for the bare `increase()` of two other counters of short pods: target A
  of panel 69 in `devops-cli.json` (`devops_cli_command_total`; the census of `job-counter-panels` prints
  `12 1` and not `11 0`), and `prometheus.stage_item_results` with the two stage templates of `sre.py`
  (`devops_cli_roadmap_stage_total`; 1.44 times the `anchored` sum in the 24 hours to
  2026-12-24T12:00Z).
- Pending an agent: file one issue for the time of the last good read of the failed deliveries. It is in
  the memory of one process, so a metrics pod always reads the last 15 minutes.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
