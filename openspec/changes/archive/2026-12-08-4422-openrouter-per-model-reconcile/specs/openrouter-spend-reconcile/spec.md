# Delta Specification: openrouter-spend-reconcile

## ADDED Requirements

### Requirement: Per-model cost report and band check in OpenRouter reconcile
`devops ai spend reconcile-openrouter` SHALL keep the daily total check, report each day model's billed `usage`, configured cost via `PricingRegistry.get_pricing` and `ModelPricing.calculate_cost`, and divergence in text and JSON outputs, exit 1 when any priced model exceeds `max(0.01 USD, 5% of billed usage)`, and mark models with `unknown` pricing source as unpriced without failing.

#### Scenario: Vendor prefix resolution, unpriced model, and out-of-band failure
- **WHEN** `tests/ai/spend/test_openrouter_reconcile.py` feeds recorded Activity rows for vendor-prefixed `deepseek/deepseek-v4.1-flash-1017` and an unknown model
- **THEN** vendor-prefixed pricing resolves cleanly, unknown models mark as unpriced with exit 0, and out-of-band models exit 1 naming the offending model
