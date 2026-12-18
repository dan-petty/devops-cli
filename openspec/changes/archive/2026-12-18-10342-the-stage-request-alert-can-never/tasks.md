# Tasks

## 1. The alert and its promtool cases (manifests)

- [x] 1.1 In `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`, change the limit series of the three `RoadmapStageGitHubRequestsHigh` cases (lines 624, 640 and 667) from `devops_cli_service_budget_limit_requests{job="roadmap-stage", instance="roadmap-stage"}` to `devops_cli_service_budget_limit_requests{job="roadmap-service"}`, and update the comments of those cases so they say the Service reports the shared budget. Keep the cases below 90% quiet and the case above 90% firing.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - This task comes first: the case above 90% must fail until task 1.2 changes the rule.
- [x] 1.2 In `k8s/devops/monitoring/prometheus-rules-values.yaml`, in `RoadmapStageGitHubRequestsHigh` (line 271), replace the right side `0.9 * max(devops_cli_service_budget_limit_requests{job="roadmap-stage"})` with `0.9 * max(devops_cli_service_budget_limit_requests{job="roadmap-service"})`. Change the comment above the rule (lines 268-270) so it says the Service reports the shared hourly budget `service.github_requests_per_hour` in `devops_cli_service_budget_limit_requests{job="roadmap-service"}`. Do not change the left side, the labels, the annotations or the `for` duration.
  - In the comment of `RoadmapServiceGitHubRequestsHigh`, correct the sentence that says a stage Job reports the shared budget: only the Service reports it to Prometheus.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`

## 2. The documents (documents)

- [x] 2.1 Update the `RoadmapStageGitHubRequestsHigh` row of the Alerting table in `docs/CLUSTER.md` (line 165) so it says the stage Jobs sent more than 90% of the shared budget that the Service reports in `devops_cli_service_budget_limit_requests{job="roadmap-service"}` (`service.github_requests_per_hour`, #4563). In the action column, replace "a new stage Job reads it" with text that says the alert compares with the budget of the Service, which reads the setting at its start, so run `devops k8s deploy-stack --stack devops` after the change. Keep the rest of the row.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Validate every specification and change.
  - Verification: `$ uv run devops openspec validate --all --strict`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 10342-the-stage-request-alert-can-never`.
- Pending an agent: after the release that holds this change is deployed to the cluster, run `uv run devops prometheus query 'pint_problem{name="RoadmapStageGitHubRequestsHigh"}' --json` and post the result in one comment on #10342; no finding may have the severity `bug` or name `devops_cli_service_budget_limit_requests`. A `warning` that the `job="roadmap-stage"` request counter is only sometimes present can stay, because stage Jobs are short-lived.
- Pending a person: mark the pull request ready and merge it.
