# Tasks

## 1. Behavior: the brain task series start at zero

- [x] 1.1 Add failing tests in `tests/roadmap/test_roadmap_brain_daily.py` for a new `prime_brain_task_series` helper: after the helper runs at a known time, the fake exporter holds a zero `devops_cli_brain_task_runs_total` for each of the 17 (task, result) pairs that the code records and no series for another pair, a `devops_cli_brain_task_last_success_timestamp_seconds` sample at the known time for each task, and a zero `devops_cli_brain_undurable_entries` for the repository
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_brain_daily.py -k brain_task_series`
- [x] 1.2 Add `prime_brain_task_series` to `src/devops_cli/roadmap/brain_audit.py` with the closed table of the 17 (task, result) pairs that `brain_upkeep.py` records, and call it from `_execute_brain_task` in `src/devops_cli/commands/roadmap_brain.py` after the dry-run check and after `open_brain_tiers` succeeds
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_brain_daily.py tests/commands/test_roadmap_brain.py`

- [x] 1.3 Add a failing test in `tests/commands/test_roadmap_brain.py` that a start with no Valkey exits 75, counts one `tempfail` run and sets no last success gauge. Then call `prime_brain_task_series` after `open_brain_tiers`, and on the `ValkeyError` path call it with `start_gauges=False` and call `record_task_metrics(task, "tempfail")`. Add a failing test that a task which raises counts one `tempfail` run and re-raises, then wrap the task call in `_execute_brain_task` in `try`/`except Exception` that calls `record_task_metrics(task, "tempfail")` and re-raises

## 2. Behavior: the person cause inflow counter starts at zero

- [x] 2.1 Add failing tests in `tests/roadmap/steps/test_roadmap_step_premise.py` and `tests/roadmap/test_roadmap_run_scoped_update.py` that a premise round in mode `on` and a watch round leave a zero `devops_cli_roadmap_person_cause_inflow_total` sample for the repository and the cause of the round before any event, and that a premise round in mode `plan` leaves no sample
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_premise.py tests/roadmap/test_roadmap_run_scoped_update.py -k person_cause_inflow`
- [x] 2.2 Call `prime_counter(ROADMAP_PERSON_CAUSE_INFLOW_TOTAL, [{"repo": repo, "cause": "premise_reject"}])` in `run_premise` in `src/devops_cli/roadmap/steps/premise.py` only when the mode is `on` and the round is not a dry run, and `prime_counter(ROADMAP_PERSON_CAUSE_INFLOW_TOTAL, [{"repo": repo, "cause": "watch_cycles"}])` at the start of `watch_round` in `src/devops_cli/roadmap/watch_row.py` after the dry-run return
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_premise.py tests/roadmap/test_roadmap_run_scoped_update.py -k person_cause_inflow`

## 3. Behavior: the Service identity refusal counter starts at zero

- [x] 3.1 Add failing tests in `tests/server/test_counter_series.py` that `prime_service_counters` creates a zero `devops_cli_service_identity_refused_total` for the identity that it is given, and that a Service with the App identity `bot-account[bot]` serves that zero series on `/metrics`
  - Verification: `$ uv run pytest -n 4 tests/server/test_counter_series.py -k identity`
- [x] 3.2 Add the `identity` keyword to `prime_service_counters` in `src/devops_cli/server/counter_series.py`, prime `CONST_SERVICE_METRIC_IDENTITY_REFUSED` for it, and pass `config.github_app.bot_login or "unknown"` at the call in `src/devops_cli/server/service.py`
  - Verification: `$ uv run pytest -n 4 tests/server/test_counter_series.py tests/server/test_service_metrics_server.py`

## 4. Text: the BrainTaskLate text, the gauge description and the panel name the last start or success

- [x] 4.1 Change the summary and the description of `BrainTaskLate` in `k8s/devops/monitoring/prometheus-rules-values.yaml` and the expected annotations of its cases in `tests/fixtures/prometheus_rules/project_brain_tests.yaml` to say that the task has not started or succeeded within 26 hours
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 4.2 Change the description of `BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS` in `src/devops_cli/telemetry/instruments.py` to say that the gauge holds the process start time until the first successful run
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
- [x] 4.3 Change the title and the description of the panel `Task time since last success` in `k8s/devops/dashboards/project-brain.json` to say that the value is the time since the last start or success, and keep its expression
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py tests/prometheus/test_dashboard_queries.py`
- [x] 4.4 Run the manual pint hook over the product rule file
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --files k8s/devops/monitoring/prometheus-rules-values.yaml`

## 5. Documents: the zero series and the new alert text

- [x] 5.1 Remove the identity-refusal exception from `src/devops_cli/docs/generator.py` and `docs/CLUSTER.md`, update the `BrainTaskLate` row of the Alerting table in `k8s/README.md`, reword the comment above `SERVICE_SERIES` in `tests/telemetry/test_telemetry_instruments.py` so that it says the panel and the alert of the identity counter read its value, and run `uv run devops docs generate` to refresh `docs/TELEMETRY.md`
  - Verification: `$ uv run devops docs check`
- [x] 5.2 Check the Alerting table of `k8s/README.md` against the product rule file after the text change
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## Workflow follow-up

- Remove the five `ignoreMetrics` entries of `k8s/monitoring/pint-watch-config.yaml` in dan-petty/homelab in dan-petty/homelab#1369, after the release that carries this change.
- Pending an agent: after the release is live and the next brain-daily, stage and watch rounds have run, run `uv run devops prometheus query 'count by (__name__)({__name__=~"devops_cli_brain_task_runs_total|devops_cli_brain_task_last_success_timestamp_seconds|devops_cli_brain_undurable_entries|devops_cli_roadmap_person_cause_inflow_total|devops_cli_service_identity_refused_total"})' --format json` and post in one comment on #9153 the result, which must hold one series for each of the five names.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
