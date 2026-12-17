# Tasks

## 1. Filter runner Job completion time to the SLO window

Kind: behavior. Reads: `k8s/devops/monitoring/slos/runner-jobs-duration.yaml`, `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`. Changes: `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml`, `k8s/devops/monitoring/slos/runner-jobs-duration.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.

- [ ] 1.1 Add three promtool cases to `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml`. Each case uses `interval: 1m` and keeps `eval_time` within the rounds bound of the monitoring tests.
  - Case "A slow runner Job that ended 7 hours ago and still exists fires no page alert": `kube_job_status_start_time{job_name="devops-cli-runner-old-01"}` with `values: '3000x541'` and `kube_job_status_completion_time{job_name="devops-cli-runner-old-01"}` with `values: '7200x541'`; a `promql_expr_test` for `slo:sli_error:ratio_rate1h{sloth_service="runner-jobs", sloth_slo="duration"}` at `9h` expects the one sample with value 0 and labels `sloth_id="runner-jobs-duration", sloth_service="runner-jobs", sloth_slo="duration", sloth_window="1h"`; an `alert_rule_test` for `RunnerJobsDuration` at `9h` expects `exp_alerts: []`.
  - Case "Slow runner Jobs that ended in the last hour still fire the page alert": two slow Jobs `devops-cli-runner-recent-01` and `devops-cli-runner-recent-02`, each with `kube_job_status_start_time` `values: '3000x121'` and `kube_job_status_completion_time` `values: '7100x121'`; an `alert_rule_test` for `RunnerJobsDuration` at `2h` expects the `page` and `ticket` alerts with labels `sloth_id: runner-jobs-duration`, `sloth_service: runner-jobs`, `sloth_slo: duration`, `sloth_severity: page` and `ticket`, and the existing `summary` and `title` annotations.
  - Case "One slow Job that ended 7 hours ago and one slow Job that ended 500 s ago keep the 1 h ratio at 1 and the 5 m ratio at 0": `devops-cli-runner-mix-old` with `kube_job_status_start_time` `values: '3000x541'` and `kube_job_status_completion_time` `values: '7200x541'`, and `devops-cli-runner-mix-recent` with `kube_job_status_start_time` `values: '27900x541'` and `kube_job_status_completion_time` `values: '31900x541'`; `promql_expr_test` entries at `9h` for `slo:sli_error:ratio_rate5m` expecting value 0 and for `slo:sli_error:ratio_rate1h` expecting value 1, with the same labels as the other recordings and `sloth_window="5m"` and `sloth_window="1h"`.
  - In the existing case "Every runner Job of the window ends in under 3,600 s, so ratio is 0 and no alert fires", set `kube_job_status_start_time` to `values: '4500x91'` and `kube_job_status_completion_time` to `values: '5000x91'` for the two Jobs.
  - In the existing case "Moderate burn (3 of 10 slow Jobs) fires only the ticket alert and no page alert", set `kube_job_status_completion_time` to `values: '10400x181'` for the ten Jobs, `kube_job_status_start_time` to `values: '6000x181'` for the three slow Jobs and to `values: '9900x181'` for the seven fast Jobs. The expected alerts stay the same.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` (fails before 1.2: the 7-hour-old Job case fires the `page` and `ticket` alerts and the mixed case records `slo:sli_error:ratio_rate5m` 1; passes after 1.3)
- [ ] 1.2 Change `error_query` and `total_query` of `k8s/devops/monitoring/slos/runner-jobs-duration.yaml` to compare the value of `kube_job_status_completion_time` with `time() - {{.window}}` inside the `max by (job_name)` aggregation. Keep the `- on (job_name)` start-time join, the `>= 3600` duration comparison and `or vector(0)` in `error_query`; keep the `> 0` guard and `or vector(1)` in `total_query`. Update the comment at line 8 and the `description` to state that each window counts only runner Jobs that ended in it, that is whose completion time is at or after the start of the window. Keep the sentence that a window with no completed runner Job reads an error ratio of 0.
  - Verification: `$ uv run pre-commit run sloth-render --hook-stage manual --all-files` (regenerates `k8s/devops/monitoring/prometheus-rules-values.yaml`; run again until the hook exits 0)
- [ ] 1.3 Check the regenerated `runner-jobs-duration` groups in `k8s/devops/monitoring/prometheus-rules-values.yaml` with the product rule tests and the dashboard query tests, and run the pint hook over the product rule file.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py tests/prometheus/test_dashboard_queries.py`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --files k8s/devops/monitoring/prometheus-rules-values.yaml`

## 2. Documents

Kind: documents. Reads: `k8s/README.md`. Changes: `k8s/README.md`.

- [ ] 2.1 Update the sentence under the Service levels table in `k8s/README.md` at line 299 to state that each window counts only runner Jobs that ended in it, that is whose completion time is at or after the start of the window. Keep the row free of an objective and of a window, and keep the sentence that a window with no completed runner Job reads an error ratio of 0. Do not change `docs/CLUSTER.md`.
  - Verification: `$ uv run pre-commit run --files k8s/README.md`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/10339-runner-job-duration-sli-counts-old/.openspec.yaml`. Changes: none.

- [ ] 3.1 Run the repository lint target, which runs the manual hooks including `sloth-render`, `pint`, `openspec-validate` and the markdown checks over all files.
  - Verification: `$ make lint`

## Workflow follow-up

- The units that SLO 2 counts do not change here: #10492 holds the runner work that makes no Job of the counted pattern.
- The copy of the two queries in `k8s/monitoring/dashboards/services.toml` of dan-petty/homelab does not change here: dan-petty/homelab#1722 holds it.
- Pending an agent: after the release that carries this change is live, run `uv run devops prometheus rules list` and post in one comment on #10339 the rows of the groups `sloth-slo-sli-recordings-runner-jobs-duration`, `sloth-slo-alerts-runner-jobs-duration` and `sloth-slo-meta-recordings-runner-jobs-duration`, which must show every rule with health `ok` and no `err` row.
