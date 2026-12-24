## MODIFIED Requirements

### Requirement: The changed alert groups select only served series

`tests/prometheus/test_k8s_monitoring_alerting.py` SHALL run `_unserved` over each expression of the real groups `roadmap-service-tools`, `roadmap-service`, `ai-spend` and `valkey-cache`, and SHALL fail when an expression selects a series that `SERVED_SERIES` does not hold or when a group is missing.

#### Scenario: A rule selects a series that nothing serves

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs and an expression of one of the 4 groups selects `litellm_spend_metric_total` while `SERVED_SERIES` lacks it
- **THEN** the test `test_the_changed_groups_select_only_served_series` fails and names the expression and the series

#### Scenario: Each series of the 4 groups is served

- **WHEN** the same command runs on the tree of the change
- **THEN** the test passes, and each selector of the 4 groups names a series of `SERVED_SERIES`, which holds `devops_cli_valkey_cache_errors_total`, `litellm_spend_metric_total`, `devops_cli_github_rate_limit_remaining`, `devops_cli_github_rate_limit_limit` and `devops_cli_service_job_create_refused`, and no series that this project does not send any more
