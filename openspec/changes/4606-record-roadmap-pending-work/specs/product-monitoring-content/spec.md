# Spec Delta

## MODIFIED Requirements

### Requirement: The shared row work series have a recording group
The group `roadmap-service-recording` of `serverFiles.devops_cli_alerting_rules.yml` SHALL hold one recording rule for each covered row work selector: the failed jobs of the last hour, the budget used ratio and the suspended rows. Each of these rules SHALL select `job=~"roadmap-service|roadmap-.+"`.

#### Scenario: The recording group holds one rule for each covered selector
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, and a covered selector with no rule, or a row work rule whose matcher is not `job=~"roadmap-service|roadmap-.+"`, fails the check

#### Scenario: Each rule carries its own name and expression
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, the failed jobs rule is `repo_lane_row:devops_cli_service_jobs_total:increase1h` and keeps the `result` label, the suspended rows rule is `repo_row_class:devops_cli_service_job_suspended:max`, and the budget rule is `service:devops_cli_service_budget_requests_per_limit:ratio` and divides the sum of `devops_cli_service_budget_spent_requests` by the sum of `devops_cli_service_budget_limit_requests`

## ADDED Requirements

### Requirement: The recording group records the pending work
The group `roadmap-service-recording` SHALL hold the rule `devops_cli:roadmap_pending_work:sum`, which records `sum(argo_workflows_gauge{phase="Pending"})` with no label. The rule has no job selector, because the controller of the Workflows serves the gauge.

#### Scenario: Two phases record one pending work series
- **WHEN** the promtool case of the group gives `argo_workflows_gauge{phase="Pending"}` the value 2 and `argo_workflows_gauge{phase="Running"}` the value 1
- **THEN** `devops_cli:roadmap_pending_work:sum` has one sample with no label and the value 2
