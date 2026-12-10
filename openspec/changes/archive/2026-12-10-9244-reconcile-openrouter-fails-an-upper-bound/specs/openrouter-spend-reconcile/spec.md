## MODIFIED Requirements

### Requirement: Per-model cost report and band check in OpenRouter reconcile
`devops ai spend reconcile-openrouter` SHALL keep the daily total check, report each day model's billed `usage`, configured cost via `PricingRegistry.get_pricing` and `ModelPricing.calculate_cost`, and divergence in text and JSON outputs, exit 1 when a priced model is out of band, and mark models with `unknown` pricing source as unpriced without failing. A model with an exact price is out of band when the absolute difference is more than `max(0.01 USD, 5% of billed usage)`.

#### Scenario: Vendor prefix resolution, unpriced model, and out-of-band failure
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds recorded Activity rows for vendor-prefixed `deepseek/deepseek-v4.1-flash-1017` and an unknown model
- **THEN** vendor-prefixed pricing resolves cleanly, unknown models mark as unpriced with exit 0, and out-of-band models exit 1 naming the offending model

#### Scenario: An exact price above the billed cost
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds one row of `deepseek/deepseek-v4.1-flash-1017`, whose price records an exact rate, with 913,414 prompt tokens, 486,016 of them cached, and 53,815 completion tokens, which costs `0.047308` USD, and the billed `usage` `0.02` USD, with the gateway total `0.02` USD
- **THEN** the model is out of band, `models_within_band` is false, and the command exits 1

## ADDED Requirements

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
