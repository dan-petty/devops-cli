# Proposal: #4422

## Why

`devops ai spend reconcile-openrouter` only compares the total daily Prometheus `litellm_spend_metric_total{api_provider="openrouter"}` sum against the total OpenRouter Activity `usage`, so it cannot identify which model's configured rate diverges from OpenRouter's billed usage.

## What Changes

- Extend `src/devops_cli/ai/spend/openrouter_reconcile.py` with `OpenRouterModelReconcile`, `openrouter_activity_rows`, and `summarize_openrouter_models` using `PricingRegistry.get_pricing` (without local server overrides) and `ModelPricing.calculate_cost`.
- Check each priced model against `max(0.01 USD, 5% of usage)` while marking `CONST_PRICING_SOURCE_UNKNOWN` models as unpriced without failing.
- Update `devops ai spend reconcile-openrouter` in `src/devops_cli/commands/ai_cost.py` to output per-model billing, configured cost, divergence, providers, and token counts in text and JSON and exit 1 when any priced model exceeds the band.

## Capabilities

- Per-model cost breakdown and band enforcement inside `devops ai spend reconcile-openrouter`.

## Impact

- Operators and CronJob `openrouter-reconcile` immediately see per-model divergence against configured rates, including vendor-prefixed names such as `deepseek/deepseek-v4.1-flash-1017`.

## Feasibility

Verified `PricingRegistry.get_pricing`, `ModelPricing.calculate_cost`, `openrouter_reconcile.py`, and `ai_cost.py`.

## Existing Tool Considered

Uses the OpenRouter Activity API (`/api/v1/activity`) and existing `PricingRegistry` / `ModelPricing`. No new external tool added.
