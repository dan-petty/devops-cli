# Tasks

## 1. The price of the dated group is the bound of the gateway

Kind: behavior. Reads: `src/devops_cli/ai/spend/pricing.py`, `src/devops_cli/ai/spend/openrouter_reconcile.py`. Changes: `src/devops_cli/ai/spend/pricing.py`, `tests/ai/spend/test_hosted_group_prices.py`, `tests/ai/spend/test_openrouter_reconcile.py`, `tests/ai/spend/test_ai_spend_dispatch.py`, `tests/ai/client/test_agent_factory.py`, `tests/ai/client/test_ai_served_by.py`, `tests/ai/client/test_roadmap_agent_run.py`.

- [x] 1.1 Two tests fail first. `tests/ai/spend/test_hosted_group_prices.py` holds that `PricingRegistry.get_pricing` returns an upper-bound price of 0.1, 0.5 and 0.007 USD for `deepseek-v4.1-flash-1214` and `openrouter/deepseek/deepseek-v4.1-flash-1214`, the old exact price for the route `:floor`, and an exact price for `qwen3.8-flash`. `tests/ai/spend/test_openrouter_reconcile.py` feeds the three rows of 2026-12-15 and the gateway spend of the bound through the `cli` fixture, and holds that the command exits 0, and that it exits 1 for a gateway spend of 2.8145 USD.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_hosted_group_prices.py tests/ai/spend/test_openrouter_reconcile.py`
- [x] 1.2 `_DEEPSEEK_V4_1_FLASH_1214_PRICE` holds 0.1, 0.5 and 0.007 USD with `upper_bound=True`, `_DEEPSEEK_V4_1_FLASH_1214_FLOOR_PRICE` holds the old exact rates for the route `:floor`, and their comments give the bound, the census of 2026-12-16 and the origin of the old rates.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_hosted_group_prices.py tests/ai/spend/test_openrouter_reconcile.py`
- [x] 1.3 The tests that read the cost of the dated group at 0.0784 USD read it at 0.1 USD, and the reconcile tests that used the dated group as the exact price use `qwen/qwen3.8-flash`.
  - Verification: `$ uv run pytest -n 4 tests/ai`

## 2. The checks of the repository

Kind: other (checks). Changes: no file.

- [x] 2.1 The command text and the generated pages are unchanged, and the documents pass their check.
  - Verification: `$ uv run devops docs generate && git diff --exit-code -- docs/ && uv run devops docs check`
- [x] 2.2 The full gate of the repository passes.
  - Verification: `$ make lint`
- [x] 2.3 The tests of the AI package pass. The full suite runs with the coverage floor in the checks of the pull request.
  - Verification: `$ uv run pytest -n 4 tests/ai`

## Criteria

- Group 1: A test with the Activity rows of 2026-12-15 proves that `devops ai spend reconcile-openrouter` exits 0 when the gateway records the bound, and a second case proves that it exits 1 for the gateway spend of the old rates.
- Group 1: A test proves that the price of the dated group records an upper bound at 0.1, 0.5 and 0.007 USD, and that the route `:floor` keeps its exact price.
- Workflow follow-up: After the release is live and the gateway config of dan-petty/homelab#1539 is applied, one Job from CronJob `openrouter-reconcile` is Complete, or it fails only on a model that is under-priced.

## Workflow follow-up

- Pending an agent: after the release is live and the gateway runs the bound, run `kubectl -n devops create job openrouter-reconcile-check --from=cronjob/openrouter-reconcile`, then `kubectl -n devops get job openrouter-reconcile-check -o jsonpath='{.status.conditions[?(@.type=="Complete")].status}'`, and `kubectl -n devops logs job/openrouter-reconcile-check`, on the first day whose Activity rows hold only calls that the bound routed. Post in one comment on #10043 the result, the providers that the log lists for `deepseek/deepseek-v4.1-flash-1214` (at least three of the seven that the census gives) and the billed `usage` against the configured cost. The criterion: After the release is live and the gateway config of dan-petty/homelab#1539 is applied, one Job from CronJob `openrouter-reconcile` is Complete, or it fails only on a model that is under-priced.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
