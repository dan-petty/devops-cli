# Tasks

## 1. The price records its bound

Kind: behavior. Reads: `src/devops_cli/ai/spend/models.py`, `src/devops_cli/ai/spend/pricing.py`. Changes: `src/devops_cli/ai/spend/models.py`, `src/devops_cli/ai/spend/pricing.py`, `tests/ai/spend/test_ai_spend_pricing.py`, `tests/ai/spend/test_hosted_group_prices.py`.

- [x] 1.1 Two tests fail first: `tests/ai/spend/test_ai_spend_pricing.py` holds that a price that a person sets in `ai.price_overrides` for `deepseek-v4.1-flash` records an exact rate, and `tests/ai/spend/test_hosted_group_prices.py` holds that `PricingRegistry.get_pricing` returns an upper-bound price for `deepseek-v4.1-flash`, `deepseek/deepseek-v4.1-flash` and `openrouter/deepseek/deepseek-v4.1-flash`, and an exact price for `deepseek-v4.1-flash-1017`.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_ai_spend_pricing.py tests/ai/spend/test_hosted_group_prices.py`
- [x] 1.2 `ModelPricing.upper_bound` defaults to `False` and carries a comment that names the ceiling, `_DEEPSEEK_V4_1_FLASH_PRICE` sets it, and its comment says that its rates are above the rates of the endpoints that served the group, gives the endpoint census of 2026-12-10, and says that the gateway does not enforce the bound.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend`

## 2. The band is one-sided for an upper-bound price

Kind: behavior. Reads: `src/devops_cli/ai/spend/openrouter_reconcile.py`, `src/devops_cli/commands/ai_cost.py`. Changes: `src/devops_cli/ai/spend/openrouter_reconcile.py`, `tests/ai/spend/test_openrouter_reconcile.py`.

- [x] 2.1 Three tests run through the `cli` fixture: the two 2026-12-08 rows of the issue exit 0 with the row of `deepseek/deepseek-v4.1-flash` within band, an upper-bound price below the billed cost exits 1 when the difference is more than the band and exits 0 when the difference is in the band, and an exact price above the billed cost exits 1. The first test fails first. The other two pass on the base too, because the two-sided band gives the same result for their rows. They keep the guard of #4422 and the allowance of the one-sided band.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_openrouter_reconcile.py`
- [x] 2.2 The predicate `_within_band` gives the one-sided rule to a price that records an upper bound and the two-sided rule to a price that records an exact rate, and `summarize_openrouter_models` reads the bound of the price that `PricingRegistry.get_pricing` returns.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend`

## 3. The checks of the repository

Kind: other (checks). Changes: no file.

- [x] 3.1 The command text and the generated pages are unchanged, and the documents pass their check.
  - Verification: `$ uv run devops docs generate && git diff --exit-code -- docs/ && uv run devops docs check`
- [x] 3.2 The full gate of the repository passes.
  - Verification: `$ make lint`
- [x] 3.3 The suite passes with the coverage floor.
  - Verification: `$ make test`

## Criteria

- Group 2: `devops ai spend reconcile-openrouter` exits 0 for the 2026-12-08 Activity rows above, and a test with these rows proves it.
- Group 2: A test proves that a model whose configured cost is lower than its billed cost by more than the band still makes the command exit 1.
- Workflow follow-up: After the release is live, one Job from CronJob `openrouter-reconcile` is Complete, or it fails only on a model that is under-priced.

## Workflow follow-up

- Pending an agent: after the release is live, run `kubectl -n devops create job openrouter-reconcile-check --from=cronjob/openrouter-reconcile` and then `kubectl -n devops get job openrouter-reconcile-check -o jsonpath='{.status.conditions[?(@.type=="Complete")].status}'` on the first day whose Activity rows OpenRouter still returns, and post the result in one comment on #9244. The criterion: After the release is live, one Job from CronJob `openrouter-reconcile` is Complete, or it fails only on a model that is under-priced. When the Job fails only on the totals, the comment gives the gap of the totals and the excess of the group `deepseek-v4.1-flash` (configured cost less billed `usage`), and the agent files an issue for the totals check (design, Risks).
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
