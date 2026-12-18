# openrouter-spend-reconcile Specification

## Purpose

Daily reconciliation between LiteLLM gateway Prometheus OpenRouter spend and OpenRouter Activity API totals (#6165).

## Requirements

### Requirement: Gateway spend of the day
The reconciliation MUST read the gateway OpenRouter spend of a day for each model at 00:00 UTC of the next day as the increase of `litellm_spend_metric_total{api_provider="openrouter"}` over `[1d]` plus the first value of each series that starts in the day. A series with no `model` label counts under `unknown`.

#### Scenario: Prometheus gives the day spend
- **WHEN** A unit test gives the Prometheus client a fake response with the series `deepseek/deepseek-v4.1-flash` at `3.5` and `deepseek/deepseek-v4.1-flash-1214` at `2.35` and runs the reader for `2026-11-17`.
- **THEN** The request holds the query `sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d])) + (sum by (model) (min_over_time(litellm_spend_metric_total{api_provider="openrouter"}[1d]) unless last_over_time(litellm_spend_metric_total{api_provider="openrouter"}[1d] offset 1d)) or sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d])) * 0)` at `2026-11-18T00:00:00Z`, and the reader returns the two values by model.

#### Scenario: The first-value term is the minimum of the range of a series that the day before does not hold
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` records the `query` parameter of the reader.
- **THEN** The query holds `sum by (model) (min_over_time(litellm_spend_metric_total{api_provider="openrouter"}[1d]) unless last_over_time(litellm_spend_metric_total{api_provider="openrouter"}[1d] offset 1d))`, and the text `[1d] offset 1d` occurs once in the query.

#### Scenario: A model with no new series keeps its increase
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` records the `query` parameter of the reader.
- **THEN** The query holds `or sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d])) * 0`, so a model that only the increase term holds is not dropped by the addition.

#### Scenario: The counter resets stay in the increase
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` records the `query` parameter of the reader.
- **THEN** The query holds `sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))` as the left side of the addition.

### Requirement: Prometheus retry
The Prometheus reader MUST retry a refused connection with a bounded backoff before it fails.

#### Scenario: The first connections are refused
- **WHEN** A unit test gives the reader a fake transport that refuses the first two connections and returns one series with the value `5.85` on the third.
- **THEN** The reader makes three attempts, waits between the attempts, and returns `5.85` for that model.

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
The command MUST exit 1 when the gateway spend of a model and its billed `usage` differ by more than 5 percent of the billed `usage`, with a floor of 0.01 USD. A model that only the gateway records, or that only OpenRouter bills, differs by its whole spend. The one exception is the model that `ai.decision_model` names while its gateway spend is zero ("The decision model without a gateway record passes the gateway check").

#### Scenario: Spend is 15 percent low
- **WHEN** A unit test calls the reconciliation for `2026-11-17` with the activity total `6.92` USD and the gateway spend `3.50` USD and `2.35` USD for the two billed models.
- **THEN** The command exits 1 and prints a message with both totals and their percentage difference.

#### Scenario: A model that only one side knows
- **WHEN** A unit test gives the gateway a series of a model that has no Activity row, and in a second run gives OpenRouter a billed model, other than the model of `ai.decision_model`, that has no gateway series.
- **THEN** The command exits 1 in each run and the JSON output names that model with `gateway_within_band` false.

### Requirement: Daily reconciliation passes within 5 percent
The command MUST exit 0 when the gateway spend of each model is within 5 percent of its billed `usage`, with a floor of 0.01 USD.

#### Scenario: Spend is within tolerance
- **WHEN** A unit test calls the reconciliation for `2026-11-17` with the activity total `6.92` USD and the gateway spend `3.90` USD and `2.70` USD for the two billed models.
- **THEN** The command exits 0 and prints a message with the difference.

#### Scenario: A low-spend day whose series are new
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds the two Activity rows of `2026-12-11`, with the billed `usage` `0.0916` USD of `deepseek/deepseek-v4.1-flash` and `0.8422` USD of `deepseek/deepseek-v4.1-flash-1214`, and the gateway spend `0.1283` USD and `0.8419` USD.
- **THEN** The command exits 0, and the JSON output has `gateway_within_band` true for `deepseek/deepseek-v4.1-flash-1214`.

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
`devops ai spend reconcile-openrouter` SHALL report each day model's billed `usage`, gateway spend, configured cost via `PricingRegistry.get_pricing` and `ModelPricing.calculate_cost`, and divergence in text and JSON outputs, exit 1 when a priced model is out of band, and mark models with `unknown` pricing source as unpriced without failing the cost band. A model with an exact price is out of band when the absolute difference is more than `max(0.01 USD, 5% of billed usage)`.

#### Scenario: Vendor prefix resolution, unpriced model, and out-of-band failure
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds recorded Activity rows for vendor-prefixed `deepseek/deepseek-v4.1-flash-1214` and an unknown model
- **THEN** vendor-prefixed pricing resolves cleanly, unknown models mark as unpriced with exit 0, and out-of-band models exit 1 naming the offending model

#### Scenario: An exact price above the billed cost
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds one row of `qwen/qwen3.8-flash`, whose price records an exact rate, with 913,414 prompt tokens, 486,016 of them cached, and 53,815 completion tokens, which costs `0.097179` USD, and the billed `usage` `0.02` USD, with the gateway spend `0.02` USD
- **THEN** the model is out of band, `models_within_band` is false, and the command exits 1

### Requirement: The band is one-sided for an upper-bound price
A model whose price records an upper bound SHALL be out of band only when its billed `usage` is more than its configured cost by more than `max(0.01 USD, 5% of billed usage)`. A configured cost above the billed cost SHALL keep the model within band, because that cost is the ceiling and no defect.

#### Scenario: The 2026-12-08 rows of an upper-bound group
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds the two 2026-12-08 Activity rows of `deepseek/deepseek-v4.1-flash` and `deepseek/deepseek-v4.1-flash-1214`, with the gateway spend `5.2673` USD and the activity total `5.3930` USD
- **THEN** `devops ai spend reconcile-openrouter` exits 0, `models_within_band` is true, and the row of `deepseek/deepseek-v4.1-flash` is within band with the configured cost `0.195713` USD against the billed `usage` `0.0663` USD

#### Scenario: An upper-bound price below the billed cost
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds one row of `deepseek/deepseek-v4.1-flash`, whose price records an upper bound, with 4,166,667 completion tokens and no prompt token, which costs `5.000000` USD, and the billed `usage` `5.3267` USD, with the gateway spend `5.3267` USD
- **THEN** the model is out of band, `models_within_band` is false, and the command exits 1

#### Scenario: An upper-bound price below the billed cost within the band
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds the same row with the billed `usage` `5.2` USD, with the gateway spend `5.2` USD
- **THEN** the difference of `0.2` USD is in the band of `0.26` USD, the model is within band, and the command exits 0

### Requirement: The gateway check is one-sided for an upper-bound price
A model whose price records an upper bound SHALL fail the gateway check only when its gateway spend is less than its billed `usage` by more than `max(0.01 USD, 5% of billed usage)`. A gateway spend above the billed cost SHALL pass, because the gateway records the ceiling on purpose. A model with an exact price SHALL fail on both sides.

#### Scenario: The 2026-12-10 rows pass although the totals are 17.43 percent apart
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds the two 2026-12-10 Activity rows, with the billed `usage` `0.8174` USD of `deepseek/deepseek-v4.1-flash` and `4.5202` USD of `deepseek/deepseek-v4.1-flash-1214`, and the gateway spend `1.9050` USD and `4.3628` USD
- **THEN** the command exits 0, `within_tolerance` and `models_within_band` are true, and `gateway_usd` is `6.2678` USD

#### Scenario: A gateway 6 percent below the billed cost
- **WHEN** the same test lowers the gateway spend of one model to 6 percent below its billed `usage`, for the exact-price model and for the upper-bound model in turn
- **THEN** the command exits 1, `within_tolerance` is false, `models_within_band` is true, and only that model has `gateway_within_band` false

#### Scenario: An exact price 6 percent above the billed cost
- **WHEN** the same test raises the gateway spend of `qwen/qwen3.8-flash` to 6 percent above its billed `usage`
- **THEN** the command exits 1 and that model has `gateway_within_band` false

#### Scenario: A shortfall of a low-spend day
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds the two Activity rows of `2026-12-11` and the gateway spend `0.7768` USD of `deepseek/deepseek-v4.1-flash-1214` against its billed `usage` `0.8422` USD
- **THEN** The command exits 1, and the JSON output has `gateway_within_band` false for `deepseek/deepseek-v4.1-flash-1214`

### Requirement: A day that many endpoints serve passes within the bound of the dated group
The price of `deepseek/deepseek-v4.1-flash-1214` SHALL be an upper bound at the `provider.max_price` of the gateway. A day on which several endpoints serve the group SHALL pass when the gateway records the bound and OpenRouter bills at most the bound.

#### Scenario: The rows of 2026-12-15
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds the three Activity rows of `2026-12-15`, with the billed `usage` `3.5938` USD of `deepseek/deepseek-v4.1-flash-1214` for 139,985,055 prompt tokens, 124,946,399 of them cached, and 5,691,777 completion tokens, `0.0495` USD of `deepseek/deepseek-v4.1-flash` and `1.1755` USD of `deepseek/deepseek-v4.1-flash-1017`, and the gateway spend `5.2244` USD, `0.0782` USD and `1.1210` USD
- **THEN** `devops ai spend reconcile-openrouter` exits 0, `within_tolerance` and `models_within_band` are true, and the configured cost of `deepseek/deepseek-v4.1-flash-1214` is `5.2244` USD

#### Scenario: A gateway that records less than the billed cost
- **WHEN** the same test lowers the gateway spend of `deepseek/deepseek-v4.1-flash-1214` to `2.8145` USD
- **THEN** the command exits 1 and the model has `gateway_within_band` false

### Requirement: A finished reconciliation Job expires after one hour
CronJob `openrouter-reconcile` in `k8s/devops/` SHALL set `spec.jobTemplate.spec.ttlSecondsAfterFinished` to `3600`, so the Job TTL controller deletes a finished Job one hour after it ends.

#### Scenario: Rendered CronJob sets the Job TTL
- **WHEN** `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "openrouter-reconcile") | select(.spec.jobTemplate.spec.ttlSecondsAfterFinished == 3600)'` runs
- **THEN** the command prints the CronJob and exits 0, and it exits 1 when the value is not `3600`

#### Scenario: Schema check accepts the manifest
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** kubeconform exits 0 and reports success for the rendered product base (a regression guard: it also exits 0 before the change)

#### Scenario: Lint check accepts the manifest
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** kube-linter exits 0 and reports no failure for `k8s/devops/cronjob-openrouter-reconcile.yaml` (a regression guard: it also exits 0 before the change)

### Requirement: CronJob keeps the failed Job history limit unset
CronJob `openrouter-reconcile` MUST keep `failedJobsHistoryLimit` unset, so the CronJob default of one failed Job applies and a later failed Job can replace the failed Job.

#### Scenario: Rendered CronJob keeps the history limit unset
- **WHEN** `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "openrouter-reconcile") | select(.spec | has("failedJobsHistoryLimit") | not)'` runs
- **THEN** the command prints the CronJob and exits 0, and it exits 1 when `failedJobsHistoryLimit` is set

### Requirement: The decision model without a gateway record passes the gateway check
`devops ai spend reconcile-openrouter` SHALL NOT apply the gateway band check to the model that `ai.decision_model` names when the gateway spend of that model is zero. The billed-versus-configured band of that model SHALL stay. This is the one exception to the gateway band check of "Daily reconciliation fails over 5 percent" and of "The gateway check is one-sided for an upper-bound price".

#### Scenario: The day of 2026-12-16 passes
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` runs `devops ai spend reconcile-openrouter --day 2026-12-16 --format json` with `DEVOPS_CLI_AI_DECISION_MODEL` set to `typesafe/jev-1.14`, an Activity row of `typesafe/jev-1.14` with 395,030 prompt tokens and 10,344 completion tokens billed `0.0165` USD, and a gateway series of `typesafe/jev-1.14` with the value `0`
- **THEN** the command exits 0, `within_tolerance` is true, the JSON row of `typesafe/jev-1.14` holds `usage_usd` `0.0165`, `configured_usd` `0.016591`, `gateway_usd` `0` and `gateway_within_band` true, and a text run of the same day exits 0 with no `[GATEWAY OUT OF BAND]` on the row of `typesafe/jev-1.14`

#### Scenario: The gateway holds no series for the decision model
- **WHEN** the same test gives the Prometheus answer no series for `typesafe/jev-1.14`
- **THEN** the command exits 0 and the JSON row of `typesafe/jev-1.14` holds `gateway_usd` `0` and `gateway_within_band` true

#### Scenario: The billed cost of the decision model disagrees with its configured price
- **WHEN** the same test bills the 395,030 prompt tokens of `typesafe/jev-1.14` at `0.20` USD, which is outside the band of the configured `0.0166` USD, with a gateway spend of zero
- **THEN** the command exits 1, `models_within_band` is false, and the text report marks the row of `typesafe/jev-1.14` with `[OUT OF BAND]`

#### Scenario: The configured decision model name is not Jev
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` sets `DEVOPS_CLI_AI_DECISION_MODEL` to `typesafe/jev-1.15` and runs the day twice, first with an Activity row of `typesafe/jev-1.15` billed `0.0165` USD and no gateway spend, then with the 395,030-token row of `typesafe/jev-1.14` billed `0.0165` USD and no gateway spend
- **THEN** the first run exits 0 with the row of `typesafe/jev-1.15` holding `gateway_within_band` true, and the second run exits 1 with the row of `typesafe/jev-1.14` holding `gateway_within_band` false

#### Scenario: No decision model is configured
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` runs the day of 2026-12-16 with no `DEVOPS_CLI_AI_DECISION_MODEL` and no `ai.decision_model` in the settings, with the 395,030-token row of `typesafe/jev-1.14` billed `0.0165` USD and no gateway spend
- **THEN** the command exits 1 and the row of `typesafe/jev-1.14` holds `gateway_within_band` false

### Requirement: The gateway check stays for every other model and for a recorded decision model
The gateway band check SHALL apply unchanged to each model of the day that is not the model of `ai.decision_model`, and to the model of `ai.decision_model` when its gateway spend is not zero. The band of an upper-bound price SHALL stay, and so SHALL the check of a model that only one side of the day records.

#### Scenario: Another model has a gateway shortfall while a decision model is configured
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` runs `devops ai spend reconcile-openrouter --day 2026-12-11 --format json` with `DEVOPS_CLI_AI_DECISION_MODEL` set to `typesafe/jev-1.14`, the two Activity rows of 2026-12-11, and the gateway spend `0.1283` USD of `deepseek/deepseek-v4.1-flash` and `0.7768` USD of `deepseek/deepseek-v4.1-flash-1214`
- **THEN** the command exits 1 and the row of `deepseek/deepseek-v4.1-flash-1214` holds `gateway_within_band` false, as the run of that day without `ai.decision_model` gives

#### Scenario: The decision model has a nonzero gateway shortfall
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` runs a day with `DEVOPS_CLI_AI_DECISION_MODEL` set to `typesafe/jev-1.14`, an Activity row of `typesafe/jev-1.14` with 11,904,762 prompt tokens billed `0.50` USD, and a gateway series of `typesafe/jev-1.14` with the value `0.40`
- **THEN** the command exits 1, `within_tolerance` is false, and the text report marks the row of `typesafe/jev-1.14` with `[GATEWAY OUT OF BAND]`

#### Scenario: A model that reads a gateway spend within the band
- **WHEN** the same test raises the gateway series of `typesafe/jev-1.14` to `0.49` USD against the billed `0.50` USD
- **THEN** the command exits 0 and the row of `typesafe/jev-1.14` holds `gateway_within_band` true

### Requirement: The report names the skipped gateway check
A model row whose gateway check the command skipped SHALL hold `gateway_check_skipped` true in the JSON output, and the text row of that model SHALL hold `[NO GATEWAY RECORD]`. Every other model row SHALL hold `gateway_check_skipped` false. The help text of the option `--tolerance` SHALL name the exception of `ai.decision_model`.

#### Scenario: The JSON and the text report of the 2026-12-16 day
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` runs the day of 2026-12-16 with `DEVOPS_CLI_AI_DECISION_MODEL` set to `typesafe/jev-1.14`, first with `--format json` and then with the default format
- **THEN** the JSON row of `typesafe/jev-1.14` holds `gateway_check_skipped` true and `gateway_within_band` true, and the text line of `typesafe/jev-1.14` holds `[NO GATEWAY RECORD]` and no `[GATEWAY OUT OF BAND]`

#### Scenario: A model that keeps the check holds no skip
- **WHEN** the test runs the day of 2026-12-11 with `DEVOPS_CLI_AI_DECISION_MODEL` set to `typesafe/jev-1.14` and the gateway spend `0.1283` USD and `0.8419` USD
- **THEN** the command exits 0 and each row of the JSON output holds `gateway_check_skipped` false

#### Scenario: The help of the tolerance option names the exception
- **WHEN** a test runs `devops ai spend reconcile-openrouter --help` and `uv run devops docs check` runs
- **THEN** the help of `--tolerance` names `ai.decision_model`, the description of the option in `docs/commands/ai.md` holds the same text, and both commands exit 0
