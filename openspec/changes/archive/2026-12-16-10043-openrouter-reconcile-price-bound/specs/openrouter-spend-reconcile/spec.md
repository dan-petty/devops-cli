## MODIFIED Requirements

### Requirement: Per-model cost report and band check in OpenRouter reconcile
`devops ai spend reconcile-openrouter` SHALL report each day model's billed `usage`, gateway spend, configured cost via `PricingRegistry.get_pricing` and `ModelPricing.calculate_cost`, and divergence in text and JSON outputs, exit 1 when a priced model is out of band, and mark models with `unknown` pricing source as unpriced without failing the cost band. A model with an exact price is out of band when the absolute difference is more than `max(0.01 USD, 5% of billed usage)`.

#### Scenario: Vendor prefix resolution, unpriced model, and out-of-band failure
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds recorded Activity rows for vendor-prefixed `deepseek/deepseek-v4.1-flash-1214` and an unknown model
- **THEN** vendor-prefixed pricing resolves cleanly, unknown models mark as unpriced with exit 0, and out-of-band models exit 1 naming the offending model

#### Scenario: An exact price above the billed cost
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds one row of `qwen/qwen3.8-flash`, whose price records an exact rate, with 913,414 prompt tokens, 486,016 of them cached, and 53,815 completion tokens, which costs `0.097179` USD, and the billed `usage` `0.02` USD, with the gateway spend `0.02` USD
- **THEN** the model is out of band, `models_within_band` is false, and the command exits 1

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

## ADDED Requirements

### Requirement: A day that many endpoints serve passes within the bound of the dated group
The price of `deepseek/deepseek-v4.1-flash-1214` SHALL be an upper bound at the `provider.max_price` of the gateway. A day on which several endpoints serve the group SHALL pass when the gateway records the bound and OpenRouter bills at most the bound.

#### Scenario: The rows of 2026-12-15
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds the three Activity rows of `2026-12-15`, with the billed `usage` `3.5938` USD of `deepseek/deepseek-v4.1-flash-1214` for 139,985,055 prompt tokens, 124,946,399 of them cached, and 5,691,777 completion tokens, `0.0495` USD of `deepseek/deepseek-v4.1-flash` and `1.1755` USD of `deepseek/deepseek-v4.1-flash-1017`, and the gateway spend `5.2244` USD, `0.0782` USD and `1.1210` USD
- **THEN** `devops ai spend reconcile-openrouter` exits 0, `within_tolerance` and `models_within_band` are true, and the configured cost of `deepseek/deepseek-v4.1-flash-1214` is `5.2244` USD

#### Scenario: A gateway that records less than the billed cost
- **WHEN** the same test lowers the gateway spend of `deepseek/deepseek-v4.1-flash-1214` to `2.8145` USD
- **THEN** the command exits 1 and the model has `gateway_within_band` false
