# openrouter-spend-reconcile delta

## MODIFIED Requirements

### Requirement: Gateway spend of the day
The reconciliation MUST read the gateway OpenRouter spend of a day for each model at 00:00 UTC of the next day as the increase of `litellm_spend_metric_total{api_provider="openrouter"}` over `[1d]` plus the first value of each series that starts in the day. A series with no `model` label counts under `unknown`.

#### Scenario: Prometheus gives the day spend
- **WHEN** A unit test gives the Prometheus client a fake response with the series `deepseek/deepseek-v4.1-flash` at `3.5` and `deepseek/deepseek-v4.1-flash-1017` at `2.35` and runs the reader for `2026-11-17`.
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

### Requirement: Daily reconciliation passes within 5 percent
The command MUST exit 0 when the gateway spend of each model is within 5 percent of its billed `usage`, with a floor of 0.01 USD.

#### Scenario: Spend is within tolerance
- **WHEN** A unit test calls the reconciliation for `2026-11-17` with the activity total `6.92` USD and the gateway spend `3.90` USD and `2.70` USD for the two billed models.
- **THEN** The command exits 0 and prints a message with the difference.

#### Scenario: A low-spend day whose series are new
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds the two Activity rows of `2026-12-11`, with the billed `usage` `0.0916` USD of `deepseek/deepseek-v4.1-flash` and `0.8422` USD of `deepseek/deepseek-v4.1-flash-1017`, and the gateway spend `0.1283` USD and `0.8419` USD.
- **THEN** The command exits 0, and its output holds no `[GATEWAY OUT OF BAND]` line for `deepseek/deepseek-v4.1-flash-1017`.

### Requirement: The gateway check is one-sided for an upper-bound price
A model whose price records an upper bound SHALL fail the gateway check only when its gateway spend is less than its billed `usage` by more than `max(0.01 USD, 5% of billed usage)`. A gateway spend above the billed cost SHALL pass, because the gateway records the ceiling on purpose. A model with an exact price SHALL fail on both sides.

#### Scenario: The 2026-12-10 rows pass although the totals are 17.43 percent apart
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds the two 2026-12-10 Activity rows, with the billed `usage` `0.8174` USD of `deepseek/deepseek-v4.1-flash` and `4.5202` USD of `deepseek/deepseek-v4.1-flash-1017`, and the gateway spend `1.9050` USD and `4.3628` USD
- **THEN** the command exits 0, `within_tolerance` and `models_within_band` are true, and `gateway_usd` is `6.2678` USD

#### Scenario: A gateway 6 percent below the billed cost
- **WHEN** the same test lowers the gateway spend of one model to 6 percent below its billed `usage`, for the exact-price model and for the upper-bound model in turn
- **THEN** the command exits 1, `within_tolerance` is false, `models_within_band` is true, and only that model has `gateway_within_band` false

#### Scenario: An exact price 6 percent above the billed cost
- **WHEN** the same test raises the gateway spend of `deepseek/deepseek-v4.1-flash-1017` to 6 percent above its billed `usage`
- **THEN** the command exits 1 and that model has `gateway_within_band` false

#### Scenario: A shortfall of a low-spend day
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds the two Activity rows of `2026-12-11` and the gateway spend `0.7768` USD of `deepseek/deepseek-v4.1-flash-1017` against its billed `usage` `0.8422` USD
- **THEN** The command exits 1, and its output holds the line `[GATEWAY OUT OF BAND]` for `deepseek/deepseek-v4.1-flash-1017`
