# Spec Delta

## ADDED Requirements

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
