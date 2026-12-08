# Design

## Decisions

- **Reuse `PricingRegistry.get_pricing(model)`**: Preserves override precedence (`ai.price_overrides`, file overrides, `_HOSTED_GROUP_PRICES`, genai-prices), strips vendor prefixes (`split("/")[-1]`), and detects unknown pricing via `CONST_PRICING_SOURCE_UNKNOWN`.
- **Group by `model` across endpoints**: Aggregates `usage`, `prompt_tokens`, `cached_tokens`, and `completion_tokens` per model while collecting distinct `provider_name` endpoints.
- **Band threshold**: Compare `abs(usage_usd - configured_usd)` against `max(0.01, 0.05 * abs(usage_usd))` while keeping the overall total reconciliation check intact.

## Rejected alternatives

- **Replacing the total check with per-model sum**: Rejected because unlogged or unattributable spend would disappear from the reconciliation check.
- **Per-endpoint band checks**: Rejected because rate checks target the model across all endpoints serving it.
