# valkey-cache-alerts Specification

## Purpose

The alert rule that tells an operator when the Valkey cache tier of the roadmap Service gets refused commands: the server answers the tier with an error, or the open breaker of the tier sends nothing. Without it a stale ACL refused 278,000 commands of the Service in 4 days and no alert fired.

## Requirements

### Requirement: The Valkey cache errors have their own alert group

The rule group `valkey-cache` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alert `ValkeyCacheCommandsRefused` and no other alert, apart from the groups `valkey-roadmap` and `project-brain` that watch other Valkey series. promtool SHALL accept the group. The Alerting table of `k8s/README.md` SHALL hold a row for the alert, and the row SHALL give the first step of the runbook.

#### Scenario: The group and its row

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, `promtool check rules` accepts the group `valkey-cache` with its warning alert, and `k8s/README.md` holds a row that names `ValkeyCacheCommandsRefused` and renders every cell of the header

### Requirement: Refused cache commands warn

`ValkeyCacheCommandsRefused` SHALL fire, by `job` and `error`, when `sum by (job, error) (increase(devops_cli_valkey_cache_errors_total{error=~"reply|auth"}[30m]))` is above 100, after 15 minutes. It SHALL count the errors `reply` and `auth` and no other error, and its summary SHALL name the job and the count.

#### Scenario: 1,000 reply errors in 30 minutes

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of a reply error counter of the Service that grows by 1,000 in 30 minutes
- **THEN** the alert fires with the job and the error `reply`, and it is quiet at the 18th minute, before the 15-minute wait ends

#### Scenario: A normal hour of 20 reply errors and another error class

- **WHEN** the promtool case holds a reply error counter that grows by 20 in 30 minutes, and a counter of the error `budget` that grows by 1,000 in 30 minutes
- **THEN** the alert stays quiet for both

#### Scenario: Samples 15 minutes apart

- **WHEN** the promtool case holds a reply error counter of the Service with one sample each 15 minutes that grows by 725 each sample
- **THEN** the alert fires with the job and the error `reply` at the 120th and the 150th minute

### Requirement: The refused-command alert names the secret check

The description of `ValkeyCacheCommandsRefused` SHALL name `devops k8s push-secrets --plan` as the first check, and SHALL end with `(k8s/README.md, Alerting)`.

#### Scenario: The text of the alert

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 1,000 reply errors in 30 minutes
- **THEN** the description of the alert holds `devops k8s push-secrets --plan` and ends with `(k8s/README.md, Alerting)`

### Requirement: The cache error cases have their own file

`tests/fixtures/prometheus_rules/valkey_cache_tests.yaml` SHALL hold the promtool cases of the group, and `tests/prometheus/test_k8s_monitoring_alerting.py` SHALL list it in `RULE_GROUP_TESTS` under the group `valkey-cache`.

#### Scenario: The suite runs the case file

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs with promtool on `PATH`
- **THEN** the suite collects `valkey_cache_tests.yaml`, its cases pass, and each case ends within `MAX_PROMTOOL_ROUNDS` rounds of its group

### Requirement: The changed alert groups select only served series

`tests/prometheus/test_k8s_monitoring_alerting.py` SHALL run `_unserved` over each expression of the real groups `roadmap-service-tools`, `roadmap-service`, `ai-spend` and `valkey-cache`, and SHALL fail when an expression selects a series that `SERVED_SERIES` does not hold or when a group is missing.

#### Scenario: A rule selects a series that nothing serves

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs and an expression of one of the 4 groups selects `litellm_spend_metric_total` while `SERVED_SERIES` lacks it
- **THEN** the test `test_the_changed_groups_select_only_served_series` fails and names the expression and the series

#### Scenario: Each series of the 4 groups is served

- **WHEN** the same command runs on the tree of the change
- **THEN** the test passes, and each selector of the 4 groups names a series of `SERVED_SERIES`, which holds the 6 names that the set lacked on main: `devops_cli_valkey_cache_errors_total`, `litellm_spend_metric_total`, `devops_cli_github_rate_limit_remaining`, `devops_cli_github_rate_limit_limit`, `devops_cli_service_job_create_refused` and `devops_cli_service_round_failures_total`
