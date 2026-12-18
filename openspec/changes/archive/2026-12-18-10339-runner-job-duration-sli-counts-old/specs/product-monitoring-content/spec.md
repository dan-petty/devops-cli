## ADDED Requirements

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
