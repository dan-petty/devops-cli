## MODIFIED Requirements

### Requirement: Gateway spend of the day
The reconciliation MUST read the gateway OpenRouter spend of a day for each model as the Prometheus value of `sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))` at 00:00 UTC of the next day. A series with no `model` label counts under `unknown`.

#### Scenario: Prometheus gives the day spend
- **WHEN** A unit test gives the Prometheus client a fake response with the series `deepseek/deepseek-v4.1-flash` at `3.5` and `deepseek/deepseek-v4.1-flash-1017` at `2.35` and runs the reader for `2026-11-17`.
- **THEN** The request holds the query `sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))` at `2026-11-18T00:00:00Z`, and the reader returns the two values by model.

### Requirement: Prometheus retry
The Prometheus reader MUST retry a refused connection with a bounded backoff before it fails.

#### Scenario: The first connections are refused
- **WHEN** A unit test gives the reader a fake transport that refuses the first two connections and returns one series with the value `5.85` on the third.
- **THEN** The reader makes three attempts, waits between the attempts, and returns `5.85` for that model.

### Requirement: Daily reconciliation fails over 5 percent
The command MUST exit 1 when the gateway spend of a model and its billed `usage` differ by more than 5 percent of the billed `usage`, with a floor of 0.01 USD. A model that only the gateway records, or that only OpenRouter bills, differs by its whole spend.

#### Scenario: Spend is 15 percent low
- **WHEN** A unit test calls the reconciliation for `2026-11-17` with the activity total `6.92` USD and the gateway spend `3.50` USD and `2.35` USD for the two billed models.
- **THEN** The command exits 1 and prints a message with both totals and their percentage difference.

#### Scenario: A model that only one side knows
- **WHEN** A unit test gives the gateway a series of a model that has no Activity row, and in a second run gives OpenRouter a billed model that has no gateway series.
- **THEN** The command exits 1 in each run and the JSON output names that model with `gateway_within_band` false.

### Requirement: Daily reconciliation passes within 5 percent
The command MUST exit 0 when the gateway spend of each model is within 5 percent of its billed `usage`, with a floor of 0.01 USD.

#### Scenario: Spend is within tolerance
- **WHEN** A unit test calls the reconciliation for `2026-11-17` with the activity total `6.92` USD and the gateway spend `3.90` USD and `2.70` USD for the two billed models.
- **THEN** The command exits 0 and prints a message with the difference.

### Requirement: Per-model cost report and band check in OpenRouter reconcile
`devops ai spend reconcile-openrouter` SHALL report each day model's billed `usage`, gateway spend, configured cost via `PricingRegistry.get_pricing` and `ModelPricing.calculate_cost`, and divergence in text and JSON outputs, exit 1 when a priced model is out of band, and mark models with `unknown` pricing source as unpriced without failing the cost band. A model with an exact price is out of band when the absolute difference is more than `max(0.01 USD, 5% of billed usage)`.

#### Scenario: Vendor prefix resolution, unpriced model, and out-of-band failure
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds recorded Activity rows for vendor-prefixed `deepseek/deepseek-v4.1-flash-1017` and an unknown model
- **THEN** vendor-prefixed pricing resolves cleanly, unknown models mark as unpriced with exit 0, and out-of-band models exit 1 naming the offending model

#### Scenario: An exact price above the billed cost
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds one row of `deepseek/deepseek-v4.1-flash-1017`, whose price records an exact rate, with 913,414 prompt tokens, 486,016 of them cached, and 53,815 completion tokens, which costs `0.047308` USD, and the billed `usage` `0.02` USD, with the gateway spend `0.02` USD
- **THEN** the model is out of band, `models_within_band` is false, and the command exits 1

## ADDED Requirements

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
