## ADDED Requirements

### Requirement: Stage input holds the Prometheus rule and the series of an alert
For an incident issue of an alert, `prepare` SHALL read each alerting rule named like the alert from Prometheus (`/api/v1/rules`) at `prometheus.url`, and the instant result of each of their expressions (`/api/v1/query`). The stage input SHALL hold each expression with a text of the series of that expression, each with its label set and its instant value. `prepare` SHALL send no Prometheus request for an issue that reports no alert.

#### Scenario: A firing alert series
- **WHEN** a recorded Prometheus rules reply holds an alerting rule named `GitHubSettingsDriftFailed` with the expression `up == 0`, and a recorded instant reply holds one series with the labels `alertname="GitHubSettingsDriftFailed", instance="api-1"` and the value `0`
- **THEN** the stage input holds the expression `up == 0`, and the task of the agent holds the label set `alertname="GitHubSettingsDriftFailed", instance="api-1"` with the value `0`

#### Scenario: An instant reply with no series
- **WHEN** a recorded instant reply holds no series
- **THEN** the stage input holds the expression, and the task of the agent states that the expression returned no series

#### Scenario: A rules reply with no rule of the alert
- **WHEN** a recorded rules reply holds alerting rules and none of them is named like the alert
- **THEN** the stage input holds no expression, `prepare` sends no instant query, and the task of the agent states that Prometheus held no alerting rule named like the alert

#### Scenario: A rule of another name
- **WHEN** a recorded rules reply holds an alerting rule named `GitHubSettingsDriftFailedV2` and no rule named `GitHubSettingsDriftFailed`
- **THEN** the stage input holds no expression

#### Scenario: A recording rule of the same name
- **WHEN** a recorded rules reply holds a rule named like the alert with the type `recording` and no alerting rule of that name
- **THEN** the stage input holds no expression

#### Scenario: Two alerting rules with one name
- **WHEN** a recorded rules reply holds two alerting rules named `GitHubSettingsDriftFailed` with the expressions `up == 0` and `up == 1`, and a recorded instant reply holds a series for each expression
- **THEN** the stage input holds both expressions, each with the series of its own expression

#### Scenario: Another issue
- **WHEN** `prepare` runs for an issue that reports no alert
- **THEN** `prepare` sends no request to Prometheus

### Requirement: The stage Workflow gives the Prometheus URL to prepare
The `prepare` container of WorkflowTemplate `roadmap-stage` in `k8s/devops/workflowtemplate-stage.yaml` SHALL carry the env `DEVOPS_CLI_PROMETHEUS_URL` of `prometheus.url`, and the `agent` and `main` containers SHALL carry none.

#### Scenario: The stage Workflow with the env validates
- **WHEN** `uv run devops k8s lint k8s/devops` runs on the change
- **THEN** the command exits 0 with the env `DEVOPS_CLI_PROMETHEUS_URL` on the `prepare` container of `k8s/devops/workflowtemplate-stage.yaml` and on neither the `agent` nor the `main` container

#### Scenario: The workflow manifests pass kubeconform
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs on the change
- **THEN** the command exits 0

### Requirement: Stage input holds the 7-day maximum and minimum of each series
When the expression selects at least one series, `prepare` SHALL read the range of the expression over `CONST_ROADMAP_STAGE_ALERT_RANGE_DAYS` days at the step `CONST_ROADMAP_STAGE_ALERT_RANGE_STEP` of 5 minutes (`/api/v1/query_range`). The text of each series SHALL hold the maximum and the minimum of its samples over that range. When the expression selects no series, `prepare` SHALL send no range query and the text SHALL hold no maximum or minimum.

#### Scenario: A range reply over 7 days
- **WHEN** a recorded range reply holds the samples of a series over 7 days whose smallest value is `0` and whose largest value is `3`
- **THEN** the task of the agent holds the label set of that series with the maximum `3` and the minimum `0`

#### Scenario: The range read uses the step of 5 minutes
- **WHEN** `prepare` sends the range query of an expression that selects a series
- **THEN** the request holds the step `5m`, and its start and end are 7 days apart

#### Scenario: An expression that selects no series
- **WHEN** the expression of the alerting rule is `1`
- **THEN** `prepare` sends no range query, and the text of the series holds the instant value and no maximum or minimum

#### Scenario: A series that the range reply does not hold
- **WHEN** the instant reply holds 2 series and the range reply holds one of them
- **THEN** the text holds a maximum and a minimum for the series that the range reply holds, and the value alone for the other series

### Requirement: The text holds each series of the range reply
The text SHALL hold each series of the range reply, also when the instant reply does not hold it. The series of the instant reply SHALL come first, and each other series of the range reply SHALL hold `value=none now` with its maximum and minimum. `prepare` SHALL send the range query also when the instant reply holds no series.

#### Scenario: A series that only the range reply holds
- **WHEN** the instant reply holds no series and the range reply holds a series with the smallest value `0` and the largest value `3`
- **THEN** the task of the agent holds the label set of that series with `value=none now`, the maximum `3` and the minimum `0`, and does not state that the expression returned no series

#### Scenario: Both replies hold no series
- **WHEN** the instant reply and the range reply hold no series
- **THEN** the task of the agent states that the expression returned no series

### Requirement: A failed Prometheus read ends the item as ci_infra
A failed read of the alerting rules, of the instant result or of the 7-day range, an unset `prometheus.url`, and a reply whose `status` is not `success` or whose body is not JSON, MUST end the item with the failure class `ci_infra` and write no plan, no agent input and no branch.

#### Scenario: A Prometheus reply that is an error
- **WHEN** a recorded rules reply, instant reply or range reply answers with an HTTP error status
- **THEN** `prepare` exits 75, the item records the class `ci_infra`, and the run writes no `work/input.json`, no branch and no pull request

#### Scenario: A Prometheus reply that is not JSON
- **WHEN** the rules endpoint answers with the body `<html>sign in</html>` and the content type `text/html`
- **THEN** the item records the class `ci_infra` and the run writes no plan

#### Scenario: A reply whose status is not success
- **WHEN** the instant reply holds the status `error` with the error text `parse error`
- **THEN** the item records the class `ci_infra` and the run writes no plan

#### Scenario: An unset Prometheus URL
- **WHEN** `prometheus.url` is unset and `prepare` runs for an alert issue that reaches the agent phase
- **THEN** the item records the class `ci_infra` with a message that names `prometheus.url`, and the run writes no plan

### Requirement: The Prometheus text of the stage input is bounded
`prepare` SHALL keep at most `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES` series and at most `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS` characters in the Prometheus text of all the rules together, and SHALL mark the text as truncated when a reply holds more of either.

#### Scenario: A reply with more series than the limit
- **WHEN** a recorded instant reply holds more series than `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES`
- **THEN** the task of the agent holds at most `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES` series and states that the text is truncated

#### Scenario: Two rules share the series limit
- **WHEN** a recorded rules reply holds two alerting rules with one name, and the instant reply of each holds series
- **THEN** the text of both rules together holds at most `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES` series and states that the text is truncated

#### Scenario: A reply with more characters than the limit
- **WHEN** a recorded reply holds series whose text is longer than `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS` characters
- **THEN** the Prometheus text of the task of the agent is at most `CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS` characters and states that the text is truncated

#### Scenario: A reply that fits the limits
- **WHEN** a recorded reply holds one series and fewer characters than the limit
- **THEN** the stage input holds the text and marks it as not truncated

### Requirement: The Prometheus text of the stage input is masked
`prepare` SHALL put the Prometheus text through `mask_secrets` of `src/devops_cli/security/sanitizer.py` before it writes the stage input.

#### Scenario: A secret-looking label value
- **WHEN** a recorded instant reply holds a label value that matches a secret pattern of `mask_secrets`
- **THEN** the stage input and the task of the agent hold the masked value and hold no secret

### Requirement: The agent phase receives no Prometheus URL
The stage input and the task of the agent MUST hold no Prometheus URL and no Prometheus credential, and the agent phase MUST NOT call the Prometheus HTTP API.

#### Scenario: The agent phase with the prepare result
- **WHEN** the task of the agent is built from a stage input that `prepare` wrote with a Prometheus URL set
- **THEN** the task holds neither the Prometheus URL nor `DEVOPS_CLI_PROMETHEUS_URL`, and the recorded Prometheus client receives no request after `prepare` returns

### Requirement: The stage task holds the series of the alert rule
The task of the agent SHALL hold each series label set that the stage input holds and SHALL state that the plan MUST NOT return the item for a live read of a series that the stage input holds. When the text is truncated, the rule SHALL cover only the series that the text shows, because the limit removed the other series. The task SHALL state that a maximum and a minimum cover only the samples for which the condition of the expression was true.

#### Scenario: A stage input with one held series
- **WHEN** the stage input holds one Prometheus series with the labels `alertname="PintRuleProblem", instance="pint-1"`
- **THEN** the task of the agent holds that label set and holds the rule that the plan MUST NOT return the item for a live read of a series that the stage input holds

#### Scenario: A truncated stage input
- **WHEN** the text of the stage input is truncated
- **THEN** the task of the agent holds the rule that the plan MUST NOT return the item for a live read of a series that the text shows, and states that a series that the limit removed can need a live read

#### Scenario: The meaning of the maximum and the minimum
- **WHEN** the task of the agent holds the series of an expression with a threshold
- **THEN** the task states that the maximum and the minimum cover only the samples for which the condition of the expression was true

#### Scenario: A rules reply with no rule of the alert
- **WHEN** the stage input holds no Prometheus series
- **THEN** the task of the agent holds no series label set and no rule against returning the item for a live read of a series
