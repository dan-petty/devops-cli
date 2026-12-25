## MODIFIED Requirements

### Requirement: The shared row work series have a recording group
The group `roadmap-service-recording` of `serverFiles.devops_cli_alerting_rules.yml` SHALL hold one recording rule for each covered row work selector: the failed jobs of the last hour, the budget used ratio and the suspended rows. Each of these rules SHALL select `job=~"roadmap-service|roadmap-.+"`. The budget used ratio SHALL also select `job!~"roadmap-stage|roadmap-implement|roadmap-fix-checks|roadmap-fix-conflict"`.

#### Scenario: The recording group holds one rule for each covered selector
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases of the group `roadmap-service-recording`
- **THEN** the command exits 0, and the group holds one rule for the failed jobs of the last hour, one rule for the budget used ratio and one rule for the suspended rows

#### Scenario: A Job reading does not change the ratio
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of a spent count of 250 requests of a limit of 500 for job `roadmap-service`, beside spent counts of 450, 400, 350 and 300, each of a limit of 500, for the jobs `roadmap-stage`, `roadmap-implement`, `roadmap-fix-checks` and `roadmap-fix-conflict`
- **THEN** the command exits 0, and the case records `service:devops_cli_service_budget_requests_per_limit:ratio` at 0.5, the reading of the Service alone, and not 0.9

#### Scenario: Each rule carries its own name and expression
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, the failed jobs rule is `repo_lane_row:devops_cli_service_jobs_total:increase1h` and keeps the `result` label, the suspended rows rule is `repo_row_class:devops_cli_service_job_suspended:max`, and the budget rule is `service:devops_cli_service_budget_requests_per_limit:ratio` and divides the maximum of `devops_cli_service_budget_spent_requests` by the maximum of `devops_cli_service_budget_limit_requests`

#### Scenario: The replicas of the Service do not add up
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of two replicas that each read 300 requests of a limit of 500, beside a third replica that reports only the limit
- **THEN** the command exits 0, and the case records `service:devops_cli_service_budget_requests_per_limit:ratio` at 0.6
