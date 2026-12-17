# Tasks

## 1. Filter runner Job completion time to the SLO window

Kind: behavior. Reads: `k8s/devops/monitoring/slos/runner-jobs-duration.yaml`, `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`. Changes: `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml`, `k8s/devops/monitoring/slos/runner-jobs-duration.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.

- [ ] 1.1 Add three promtool cases to `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml`. Each case uses `interval: 1m` and keeps `eval_time` within the rounds bound of the monitoring tests.
  - Case "A slow runner Job that ended 7 hours ago and still exists fires no page alert": `kube_job_status_start_time{job_name="devops-cli-runner-old-01"}` with `values: '3000x541'` and `kube_job_status_completion_time{job_name="devops-cli-runner-old-01"}` with `values: '7200x541'`; a `promql_expr_test` for `slo:sli_error:ratio_rate1h{sloth_service="runner-jobs", sloth_slo="duration"}` at `9h` expects the one sample with value 0 and labels `sloth_id="runner-jobs-duration", sloth_service="runner-jobs", sloth_slo="duration", sloth_window="1h"`; an `alert_rule_test` for `RunnerJobsDuration` at `9h` expects `exp_alerts: []`.
  - Case "Slow runner Jobs that ended in the last 30 minutes still fire the page alert": two slow Jobs `devops-cli-runner-recent-01` and `devops-cli-runner-recent-02`, each with `kube_job_status_start_time` `values: '3000x121'` and `kube_job_status_completion_time` `values: '7100x121'`; an `alert_rule_test` for `RunnerJobsDuration` at `2h` expects the `page` and `ticket` alerts with labels `sloth_id: runner-jobs-duration`, `sloth_service: runner-jobs`, `sloth_slo: duration`, `sloth_severity: page` and `ticket`, and the existing `summary` and `title` annotations.
  - Case "One slow Job that ended 7 hours ago and one slow Job that ended 500 s ago keep the 1 h ratio at 1 and the 5 m ratio at 0": `devops-cli-runner-mix-old` with `kube_job_status_start_time` `values: '3000x541'` and `kube_job_status_completion_time` `values: '7200x541'`, and `devops-cli-runner-mix-recent` with `kube_job_status_start_time` `values: '27900x541'` and `kube_job_status_completion_time` `values: '31900x541'`; `promql_expr_test` entries at `9h` for `slo:sli_error:ratio_rate5m` expecting value 0 and for `slo:sli_error:ratio_rate1h` expecting value 1, with the same labels as the other recordings and `sloth_window="5m"` and `sloth_window="1h"`.
  - In the existing case "Every runner Job of the window ends in under 3,600 s, so ratio is 0 and no alert fires", set `kube_job_status_start_time` to `values: '4500x91'` and `kube_job_status_completion_time` to `values: '5000x91'` for the two Jobs.
  - In the existing case "Moderate burn (3 of 10 slow Jobs) fires only the ticket alert and no page alert", set `kube_job_status_completion_time` to `values: '10400x181'` for the ten Jobs, `kube_job_status_start_time` to `values: '6000x181'` for the three slow Jobs and to `values: '9900x181'` for the seven fast Jobs. The expected alerts stay the same.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` (fails before 1.2: the 7-hour-old Job case fires the `page` and `ticket` alerts and the mixed case records `slo:sli_error:ratio_rate5m` 1; passes after 1.3)
- [ ] 1.2 Change `error_query` and `total_query` of `k8s/devops/monitoring/slos/runner-jobs-duration.yaml` to compare the value of `kube_job_status_completion_time` with `time() - {{.window}}` inside the `max by (job_name)` aggregation. Keep the `- on (job_name)` start-time join, the `>= 3600` duration comparison and `or vector(0)` in `error_query`; keep the `> 0` guard and `or vector(1)` in `total_query`. Update the comment at line 8 and the `description` to state that each window counts only runner Jobs that ended in it, that is whose completion time is at or after the start of the window. Keep the sentence that a window with no completed runner Job reads an error ratio of 0.
  - Verification: `$ uv run pre-commit run sloth-render --hook-stage manual --all-files` (regenerates `k8s/devops/monitoring/prometheus-rules-values.yaml`; run again until the hook exits 0)
- [ ] 1.3 Check the regenerated `runner-jobs-duration` groups in `k8s/devops/monitoring/prometheus-rules-values.yaml` with the product rule tests and the dashboard query tests, and run the pint hook over the product rule file.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py tests/prometheus/test_dashboard_queries.py`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --files k8s/devops/monitoring/prometheus-rules-values.yaml`

## 2. Runner Jobs panels read the period record

Kind: behavior. Reads: `k8s/devops/dashboards/roadmap-pipeline.json`, `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`, `tests/prometheus/test_dashboard_queries.py`. Changes: `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`, `k8s/devops/dashboards/roadmap-pipeline.json`.

- [ ] 2.1 In the group "runner Jobs: the tiles and charts read the series of the one runner Jobs SLO" of `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`, add the input series `slo:sli_error:ratio_rate4w{sloth_service="runner-jobs", sloth_slo="duration"}` with `values: "0.125x672"`. Set the `expr` of the cases of the three panels to the queries of 2.2. The SLI case expects 0.875, and the two budget cases expect 0.5.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py` (fails before 2.2: the `expr` of three cases is not the query of its target; passes after 2.2)
- [ ] 2.2 In `k8s/devops/dashboards/roadmap-pipeline.json`, replace `max(avg_over_time((...ratio_rate1h... == ...ratio_rate1h...)[28d:1h]))` with `max(slo:sli_error:ratio_rate4w{sloth_service="runner-jobs", sloth_slo="duration"})` in the panels "Runner Jobs SLI: Jobs that end in time", "Runner Jobs error budget: left over 28 days" and "Runner Jobs error budget: left over the rolling 28 days". In the two tile descriptions, replace the sentences "The query takes the mean of the 1-hour error ratio over the 28 days, one sample each hour. An hour with no run adds no sample." with "The query reads the error ratio of the 28-day period: the slow Jobs that ended, divided by the Jobs that ended. An hour with no run does not change it."
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py tests/grafana/test_grafana_dashboards.py tests/telemetry/test_telemetry_instruments.py`
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json`

## 3. Documents

Kind: documents. Reads: `k8s/README.md`, `docs/CLUSTER.md`, `docs/guidelines/sre.md`, `k8s/devops/cronjob-roadmap-incident.yaml`, `src/devops_cli/roadmap/incident.py`, `tests/commands/test_roadmap_step_incident.py`. Changes: the same files.

- [ ] 3.1 Update the sentence under the Service levels table in `k8s/README.md` at line 301 to state that each window counts only runner Jobs that ended in it, that is whose completion time is at or after the start of the window. Keep the row free of an objective and of a window, and keep the sentence that a window with no completed runner Job reads an error ratio of 0.
  - Verification: `$ uv run pre-commit run --files k8s/README.md`
- [ ] 3.2 Correct each text that says the `runner-jobs/duration` count holds each slow Job object that still exists. Each one states that the count holds only the slow Jobs that ended in the counted time.
  - `docs/CLUSTER.md`, "Sloth page alerts": replace the sentence that starts "The SLI of `runner-jobs/duration` counts the slow Job objects".
  - `k8s/README.md`, "Alerting": replace the sentence that starts "For `runner-jobs/duration` that count".
  - `k8s/devops/cronjob-roadmap-incident.yaml`: replace the header comment sentence about `runner-jobs/duration`.
  - `src/devops_cli/roadmap/incident.py`: replace the `runner-jobs/duration` sentence of the `_sloth_page_signal` docstring.
  - `tests/commands/test_roadmap_step_incident.py`: remove the clause "one slow Job that still exists gives a ratio of 1 for as long as it exists" from the docstring of `test_step_files_nothing_when_one_event_failed_in_the_last_hour`.
  - `docs/guidelines/sre.md`, "Sloth page alerts": remove the three sentences from "An SLI that counts the objects that still exist is not a counter" to "with no bad event in the last hour."
  - Verification: `$ ! git grep -nE "slow Job( objects?)? that still|objects that still exist" -- src docs/CLUSTER.md docs/guidelines k8s tests/commands`
  - Verification: `$ uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: `openspec/changes/10339-runner-job-duration-sli-counts-old/.openspec.yaml`. Changes: none.

- [ ] 4.1 Run the repository lint target, which runs the manual hooks including `sloth-render`, `pint`, `openspec-validate` and the markdown checks over all files.
  - Verification: `$ make lint`

## Workflow follow-up

- The units that SLO 2 counts do not change here: #10492 holds the runner work that makes no Job of the counted pattern.
- The copy of the two queries in `k8s/monitoring/dashboards/services.toml` of dan-petty/homelab does not change here: dan-petty/homelab#1722 holds it.
- Pending an agent: after the release that carries this change is live, run `uv run devops prometheus rules list` and post in one comment on #10339 the rows of the groups `sloth-slo-sli-recordings-runner-jobs-duration`, `sloth-slo-alerts-runner-jobs-duration` and `sloth-slo-meta-recordings-runner-jobs-duration`, which must show every rule with health `ok` and no `err` row.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
