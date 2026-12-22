# Proposal: #10680

## Why
`devops_cli_ai_tokens_total` emitted `type="cache_read"` but not `type="cache_write"`, and `devops ai cost report --by model` did not show the cache-read share for each model.

## What Changes
- Emit `devops_cli_ai_tokens_total` with `type="cache_write"` in `src/devops_cli/ai/spend/ledger.py` when `cache_write_tokens > 0`.
- Aggregate `cache_read_tokens` in `_QUERY_MODEL_BREAKDOWN` and `ModelSpendSummary`.
- Add the `Cache-Read Share` column (`cache_read_tokens / prompt_tokens`, `0.0%` when `prompt_tokens == 0`) to `_render_models_table` in `src/devops_cli/commands/ai_cost.py`.
- Extend `tests/ai/spend/test_ai_spend_ledger_cache_tokens.py` with cache-write metric and cost-report share tests.

## Capabilities
- `ai-spend-pricing`: Exports `type="cache_write"` token metrics and reports cache-read share per model.

## Impact
Operators can track both cache reads and cache writes on the existing `devops_cli_ai_tokens_total` series and see cache-read share in `devops ai cost report --by model`.

## Feasibility
Verified against `src/devops_cli/ai/spend/ledger.py`, `src/devops_cli/ai/spend/models.py`, and `src/devops_cli/commands/ai_cost.py`.

## Existing Tool Considered
Reuses the existing `devops_cli_ai_tokens_total` counter (`row` label) and `devops ai cost report` table; dashboard panel is deferred to `dan-petty/homelab#1830`.
