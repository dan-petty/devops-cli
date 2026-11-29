# openrouter-spend-reconcile Specification

## Purpose

Daily reconciliation between LiteLLM gateway Prometheus OpenRouter spend and OpenRouter Activity API totals (#6165).

## Requirements

### Requirement: Gateway spend of the day
The reconciliation MUST read the gateway OpenRouter spend of a day as the Prometheus value of `sum(increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))` at 00:00 UTC of the next day.

#### Scenario: Prometheus gives the day spend
- **WHEN** A unit test gives the Prometheus client a fake response with the value `5.85` and runs the reader for `2026-11-17`.
- **THEN** The request holds the query `sum(increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))` at `2026-11-18T00:00:00Z`, and the reader returns `5.85`.

### Requirement: Prometheus retry
The Prometheus reader MUST retry a refused connection with a bounded backoff before it fails.

#### Scenario: The first connections are refused
- **WHEN** A unit test gives the reader a fake transport that refuses the first two connections and returns `5.85` on the third.
- **THEN** The reader makes three attempts, waits between the attempts, and returns `5.85`.

### Requirement: Activity request
The activity reader MUST request the OpenRouter activity endpoint for the day with the gateway key as a bearer token.

#### Scenario: The request names the day and the key
- **WHEN** A unit test runs the reader for `2026-11-17` with `DEVOPS_CLI_OPENROUTER_API_KEY` set to a test key and a fake HTTP transport.
- **THEN** The recorded request is `GET https://openrouter.ai/api/v1/activity?date=2026-11-17` with the header `Authorization: Bearer <test key>`.

### Requirement: Activity total of the day
The activity reader MUST sum the `usage` field of the rows of the requested day.

#### Scenario: Rows of another day are ignored
- **WHEN** A unit test gives the reader a recorded activity response with two rows of `2026-11-17` whose `usage` is `4.10` and `2.82`, and one row of `2026-11-16`.
- **THEN** The reader returns `6.92`.

### Requirement: Daily reconciliation fails over 5 percent
The command MUST exit 1 when the gateway spend and the activity total of a day differ by more than 5 percent.

#### Scenario: Spend is 15 percent low
- **WHEN** A unit test calls the reconciliation with the gateway total `5.85` USD and the activity total `6.92` USD for `2026-11-17`.
- **THEN** The command exits 1 and prints a message with both totals and their percentage difference.

### Requirement: Daily reconciliation passes within 5 percent
The command MUST exit 0 when the two daily totals differ by at most 5 percent.

#### Scenario: Spend is within tolerance
- **WHEN** A unit test calls the reconciliation with the gateway total `6.60` USD and the activity total `6.92` USD for `2026-11-17`.
- **THEN** The command exits 0 and prints a message with the difference.

### Requirement: Daily reconciliation CronJob
A CronJob MUST run `ai spend reconcile-openrouter` once each day in namespace `devops`.

#### Scenario: The rendered CronJob has the schedule, the args and the label
- **WHEN** `uv run devops ci --check --only k8s` validates the rendered devops manifests.
- **THEN** The check passes and the CronJob `openrouter-reconcile` has a daily schedule, the args `ai spend reconcile-openrouter`, the variable `DEVOPS_CLI_PROMETHEUS_URL` set to `http://prometheus-server.monitoring.svc.cluster.local:9090`, and the pod label `app.kubernetes.io/name: openrouter-reconcile`.

### Requirement: Reconciliation key
Secret `devops/openrouter-activity` MUST hold `DEVOPS_CLI_OPENROUTER_API_KEY` adopted from key `openrouter-api-key` of Secret `llm/llm-gateway-secrets`.

#### Scenario: The cluster Secret plan adopts the key
- **WHEN** A unit test builds the cluster Secret plan.
- **THEN** The `devops/openrouter-activity` Secret holds `DEVOPS_CLI_OPENROUTER_API_KEY` with an `adopt_from` reference to key `openrouter-api-key` of Secret `llm/llm-gateway-secrets`.

### Requirement: Reconciliation alert
A Prometheus rule MUST alert when the daily reconciliation Job fails.

#### Scenario: The rule selects the failed Job
- **WHEN** `uv run devops ci --check --only k8s` validates the rendered monitoring rules.
- **THEN** The check passes and the rule expression selects `kube_job_status_failed` of the Job `openrouter-reconcile`.

### Requirement: Egress to Prometheus
The `devops` egress rule MUST allow TCP 9090 to `monitoring` for the pods that carry the label `app.kubernetes.io/name: openrouter-reconcile` only.

#### Scenario: The egress rule selects the reconciliation pods
- **WHEN** `uv run devops ci --check --only k8s` validates the rendered network policies.
- **THEN** The check passes and the `devops` egress rule that names `monitoring` on port 9090 selects the pod label `app.kubernetes.io/name: openrouter-reconcile` and no other pod.
