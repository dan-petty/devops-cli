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
The activity reader MUST request the OpenRouter activity endpoint for the day with the management key as a bearer token. The inference key of the gateway cannot read the activity endpoint (#8342).

#### Scenario: The request names the day and the key
- **WHEN** A unit test runs the reader for `2026-11-17` with `DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY` set to a test key and a fake HTTP transport.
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
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates the rendered devops manifests.
- **THEN** The check passes and the CronJob `openrouter-reconcile` has a daily schedule, the args `ai spend reconcile-openrouter`, the variable `DEVOPS_CLI_PROMETHEUS_URL` set to `http://prometheus-server.monitoring.svc.cluster.local:9090`, and the pod label `app.kubernetes.io/name: openrouter-reconcile`.

### Requirement: Reconciliation alert
A Prometheus rule MUST alert when the daily reconciliation Job fails.

#### Scenario: The rule selects the failed Job
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates the rendered monitoring rules.
- **THEN** The check passes and the rule expression selects `kube_job_status_failed` of the Job `openrouter-reconcile`.

### Requirement: Egress to Prometheus
The `devops` egress rule MUST allow TCP 9090 to `monitoring` for the pods that carry the label `app.kubernetes.io/name: openrouter-reconcile` only.

#### Scenario: The egress rule selects the reconciliation pods
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates the rendered network policies.
- **THEN** The check passes and the `devops` egress rule that names `monitoring` on port 9090 selects the pod label `app.kubernetes.io/name: openrouter-reconcile` and no other pod.

### Requirement: The inference key is no reconciliation key
The command MUST NOT use `DEVOPS_CLI_OPENROUTER_API_KEY` for the activity request.

#### Scenario: Only the inference key is set
- **WHEN** A unit test runs the command with `DEVOPS_CLI_OPENROUTER_API_KEY` set and `DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY` empty.
- **THEN** The command exits 1 and its message names the management key.

### Requirement: Management key Secret
Secret `devops/openrouter-activity` MUST hold `DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY` from the keyring value `openrouter_management_key`. The row MUST NOT adopt the key of Secret `llm/llm-gateway-secrets`, because that key is an inference key (#8342).

#### Scenario: The cluster Secret plan reads the management key
- **WHEN** A unit test builds the cluster Secret plan.
- **THEN** The `devops/openrouter-activity` Secret holds `DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY` with no `adopt_from` reference.

### Requirement: Per-model cost report and band check in OpenRouter reconcile
`devops ai spend reconcile-openrouter` SHALL keep the daily total check, report each day model's billed `usage`, configured cost via `PricingRegistry.get_pricing` and `ModelPricing.calculate_cost`, and divergence in text and JSON outputs, exit 1 when a priced model is out of band, and mark models with `unknown` pricing source as unpriced without failing. A model with an exact price is out of band when the absolute difference is more than `max(0.01 USD, 5% of billed usage)`.

#### Scenario: Vendor prefix resolution, unpriced model, and out-of-band failure
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds recorded Activity rows for vendor-prefixed `deepseek/deepseek-v4.1-flash-1017` and an unknown model
- **THEN** vendor-prefixed pricing resolves cleanly, unknown models mark as unpriced with exit 0, and out-of-band models exit 1 naming the offending model

#### Scenario: An exact price above the billed cost
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds one row of `deepseek/deepseek-v4.1-flash-1017`, whose price records an exact rate, with 913,414 prompt tokens, 486,016 of them cached, and 53,815 completion tokens, which costs `0.047308` USD, and the billed `usage` `0.02` USD, with the gateway total `0.02` USD
- **THEN** the model is out of band, `models_within_band` is false, and the command exits 1

### Requirement: The band is one-sided for an upper-bound price
A model whose price records an upper bound SHALL be out of band only when its billed `usage` is more than its configured cost by more than `max(0.01 USD, 5% of billed usage)`. A configured cost above the billed cost SHALL keep the model within band, because that cost is the ceiling and no defect.

#### Scenario: The 2026-12-08 rows of an upper-bound group
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds the two 2026-12-08 Activity rows of `deepseek/deepseek-v4.1-flash` and `deepseek/deepseek-v4.1-flash-1017`, with the gateway total `5.2673` USD and the activity total `5.3930` USD
- **THEN** `devops ai spend reconcile-openrouter` exits 0, `models_within_band` is true, and the row of `deepseek/deepseek-v4.1-flash` is within band with the configured cost `0.195713` USD against the billed `usage` `0.0663` USD

#### Scenario: An upper-bound price below the billed cost
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds one row of `deepseek/deepseek-v4.1-flash`, whose price records an upper bound, with 4,166,667 completion tokens and no prompt token, which costs `5.000000` USD, and the billed `usage` `5.3267` USD, with the gateway total `5.3267` USD
- **THEN** the model is out of band, `models_within_band` is false, and the command exits 1

#### Scenario: An upper-bound price below the billed cost within the band
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds the same row with the billed `usage` `5.2` USD, with the gateway total `5.2` USD
- **THEN** the difference of `0.2` USD is in the band of `0.26` USD, the model is within band, and the command exits 0
