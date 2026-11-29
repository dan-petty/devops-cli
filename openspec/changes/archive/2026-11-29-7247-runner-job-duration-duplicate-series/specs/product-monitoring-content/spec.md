## ADDED Requirements

### Requirement: Duplicate Job series collapse before the duration join and total count
The `slo-runner-jobs-duration` spec SHALL collapse duplicate time series per `job_name` with `max by (job_name)` on each side of the `error_query` subtraction and on the completion metric inside `total_query`.

#### Scenario: Duplicate Job series do not fail the ratio or inflate the count
- **WHEN** `uv run devops ci test tests/prometheus/test_k8s_monitoring_alerting.py` runs with two `kube_job_status_start_time` and two `kube_job_status_completion_time` series for the same `job_name`
- **THEN** the command exits 0, the recorded error ratio equals the ratio over distinct Jobs, and 10 duplicated Jobs stay below the 20-event guard
