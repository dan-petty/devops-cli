# Tasks

## 1. Behavior: the row useful counter starts at zero

- [x] 1.1 Add failing tests in `tests/roadmap/test_roadmap_row_useful.py`: a call of `measure_useful` with `write=True` for the `resolve` row and a store that holds no due item leaves a `devops_cli_roadmap_row_useful_total` sample with the value 0 for `useful="true"` and one for `useful="false"`; the same for the `split` row; a call with `write=False` leaves the two zero samples and counts no item; a plan run of `run_split` does the same; a call with one due item leaves the two zero samples and one sample with the value 1. Change the helper `_row_points` of that file so it returns the points a run counted, that is the points whose value is not 0, and keep the existing assertions passing.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_row_useful.py`
- [x] 1.2 Call `prime_counter(ROADMAP_ROW_USEFUL_TOTAL, [{"row": row.value, "useful": "true"}, {"row": row.value, "useful": "false"}])` in a function `start_useful_count(row)` of `src/devops_cli/roadmap/resolve_measure.py`, call it as the first statement of `measure_useful` and in the plan branch of `run_split`, import `prime_counter` from `devops_cli.telemetry.instruments`, and say in the module docstring that each row run starts the series at zero for its row and both `useful` values.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_row_useful.py`
- [x] 1.3 Run the tests of the callers of `measure_useful` so that no case of a live run that now leaves two zero samples fails, and fix a case that reads the points of the counter or the count of series without the zero samples: `tests/roadmap/test_roadmap_resolve_answer.py`, `tests/roadmap/test_roadmap_resolve.py`, `tests/roadmap/test_roadmap_resolve_phases.py`, `tests/roadmap/split/test_roadmap_split.py` and `tests/commands/test_roadmap_split.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/test_roadmap_resolve.py tests/roadmap/test_roadmap_resolve_phases.py tests/roadmap/split/test_roadmap_split.py tests/commands/test_roadmap_split.py`

## 2. Manifests: the runner jobs SLI records a zero ratio with no completed Job

- [x] 2.1 Add the case "no runner Job completed in the window" to `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml`: no `input_series`, `promql_expr_test` entries for `slo:sli_error:ratio_rate5m{sloth_service="runner-jobs", sloth_slo="duration"}` and `slo:sli_error:ratio_rate4w{sloth_service="runner-jobs", sloth_slo="duration"}` that each expect one sample of the value 0 at 10 minutes, and an `alert_rule_test` entry for `RunnerJobsDuration` at 10 minutes with `exp_alerts: []`. Keep the case within the rounds bound of the monitoring tests. The `exp_samples` labels of the two recordings include `sloth_window="5m"` and `sloth_window="4w"`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 2.2 Append `or vector(1)` to `total_query` of `sli.events` in `k8s/devops/monitoring/slos/runner-jobs-duration.yaml`, and add to its comment and to its `description` that a window with no completed runner Job counts one valid event with no error event, so the error ratio reads 0.
  - Verification: `$ uv run pre-commit run sloth-render --hook-stage manual --all-files`
- [x] 2.3 Check the regenerated groups of `k8s/devops/monitoring/prometheus-rules-values.yaml` with the product rule file tests and the dashboard query tests, which must pass and keep the alerts of the four existing promtool cases of the SLO.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py tests/prometheus/test_dashboard_queries.py`
- [x] 2.4 Run the manual pint hook over the product rule file.
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --files k8s/devops/monitoring/prometheus-rules-values.yaml`

## 3. Documents: the SLO 2 text states the zero ratio

- [x] 3.1 Add to the SLO 2 row of the Service levels table in `k8s/README.md` that the denominator is 1 when no runner Job ended, and add to the sentence under that table (`k8s/README.md:296`) that a window with no completed runner Job reads an error ratio of 0, keeping the row free of an objective and of a window.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that carries this change is live and one `resolve` run and one `split` run have finished, run `uv run devops prometheus query 'pint_problem{severity=~"bug|fatal", name=~"RoadmapResolveUsefulShareLow|RoadmapSplitUsefulShareLow|RunnerJobsDuration|slo:sli_error:ratio_rate5m|slo:sli_error:ratio_rate4w"}' --format json` and post in one comment on #10049 the result, which must hold no series.
- Pending an agent: in the same comment, run `uv run devops prometheus query 'count by (row, useful) (devops_cli_roadmap_row_useful_total)' --format json` and post the result, which must hold the four series of the two rows.
- Pending a person: mark the pull request ready and merge it.
