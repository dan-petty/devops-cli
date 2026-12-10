# Tasks

## 1. The price records its bound

Kind: behavior. Reads: `src/devops_cli/ai/spend/models.py`, `src/devops_cli/ai/spend/pricing.py`. Changes: `src/devops_cli/ai/spend/models.py`, `src/devops_cli/ai/spend/pricing.py`, `tests/ai/spend/test_ai_spend_pricing.py`, `tests/ai/spend/test_hosted_group_prices.py`.

- [ ] 1.1 Two tests fail first: `tests/ai/spend/test_ai_spend_pricing.py` holds that a `ModelPricing` that names no bound records an exact rate, and `tests/ai/spend/test_hosted_group_prices.py` holds that `PricingRegistry.get_pricing` returns an upper-bound price for `deepseek-v4.1-flash`, `deepseek/deepseek-v4.1-flash` and `openrouter/deepseek/deepseek-v4.1-flash`, and an exact price for `deepseek-v4.1-flash-1017`.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_ai_spend_pricing.py tests/ai/spend/test_hosted_group_prices.py`
- [ ] 1.2 `ModelPricing.upper_bound` defaults to `False` and carries a comment that names the ceiling, `_DEEPSEEK_V4_1_FLASH_PRICE` sets it, and its comment says that its rates are the top of what the providers of the group charge.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend`

## 2. The band is one-sided for an upper-bound price

Kind: behavior. Reads: `src/devops_cli/ai/spend/openrouter_reconcile.py`, `src/devops_cli/commands/ai_cost.py`. Changes: `src/devops_cli/ai/spend/openrouter_reconcile.py`, `tests/ai/spend/test_openrouter_reconcile.py`.

- [ ] 2.1 Three tests fail first, each through the `cli` fixture: the two 2026-12-08 rows of the issue exit 0 with the row of `deepseek/deepseek-v4.1-flash` within band, an upper-bound price below the billed cost exits 1, and an exact price above the billed cost exits 1.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_openrouter_reconcile.py`
- [ ] 2.2 The predicate `_within_band` gives the one-sided rule to a price that records an upper bound and the two-sided rule to a price that records an exact rate, and `summarize_openrouter_models` reads the bound of the price that `PricingRegistry.get_pricing` returns.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend`

## 3. The checks of the repository

Kind: other (checks). Changes: no file.

- [ ] 3.1 The command text and the generated pages are unchanged, and the documents pass their check.
  - Verification: `$ uv run devops docs generate && git diff --exit-code -- docs/ && uv run devops docs check`
- [ ] 3.2 The full gate of the repository passes.
  - Verification: `$ make lint`
- [ ] 3.3 The suite passes with the coverage floor.
  - Verification: `$ make test`

## Workflow follow-up

- Pending an agent: after the release is live, run `kubectl -n devops create job openrouter-reconcile-check --from=cronjob/openrouter-reconcile` and then `kubectl -n devops get job openrouter-reconcile-check -o jsonpath='{.status.conditions[?(@.type=="Complete")].status}'` on the first day whose Activity rows OpenRouter still returns, and post the result in one comment on #9244: the Job is Complete, or it fails only on a model whose configured cost is lower than its billed cost.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
