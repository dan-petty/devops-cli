# Proposal: The band of the OpenRouter reconcile is one-sided for an upper-bound price

## Why

Issue #9244. `devops ai spend reconcile-openrouter` exits 1 for 2026-12-08 because the gateway group `deepseek-v4.1-flash` is out of band: billed `usage` $0.0663 USD against a configured cost of $0.1957 USD. The configured rates of the group (0.3, 1.2 and 0.006 USD per million prompt, completion and cache-read tokens) are the list price of the model on 2026-11-13, above the rates of the endpoints that served the group, so a configured cost above the billed cost is no defect. The band check of #4422 is two-sided, so it also fails a model whose configured cost is above its billed cost. CronJob `openrouter-reconcile` runs the command each day at 01:17 UTC, and it fails on each day that the group carries traffic, although the totals of the day are 2.33% apart and no model is under-priced. `KubeCronJobJobFailed` fires for a cost that is correct by design.

## What Changes

- `ModelPricing` holds `upper_bound`, a boolean that is `False` for a price that names no bound, and the built-in price of the gateway group `deepseek-v4.1-flash` records an upper bound.
- The per-model band check of `devops ai spend reconcile-openrouter` is one-sided for a price that records an upper bound: a model is out of band only when its billed `usage` is more than its configured cost by more than `max(0.01 USD, 5% of billed usage)`. A price that records an exact rate keeps the two-sided band of #4422, so an under-priced model still fails the command.
- The text and JSON outputs of the command keep their lines and their fields, and the exit status still follows `passed`; only the value of `within_band` of a model whose price records an upper bound changes.
- `devops ai cost list-pricing --json`, `devops ai cost list-pricing --format yaml` and a `pricing_overrides.json` that `set-price` writes show `upper_bound` on each price, because the field is part of the model that they dump. No command name, option or manifest changes.
- The spec deltas record the rule: the requirement of `openrouter-spend-reconcile` that holds the band check is modified, and `ai-spend-pricing` gains the requirement that a price records its bound.

The command is a consumer-observable behavior, so this change carries a spec delta.

## Capabilities

### New Capabilities

None. The rule belongs to a capability that already holds it.

### Modified Capabilities

- `ai-spend-pricing`: a price records whether its rates are an upper bound, and the built-in price of the group `deepseek-v4.1-flash` records one.
- `openrouter-spend-reconcile`: the per-model band of the reconcile command is one-sided for a price that records an upper bound.

## Impact

- `src/devops_cli/ai/spend/models.py`: one field of `ModelPricing`.
- `src/devops_cli/ai/spend/pricing.py`: one keyword argument of `_DEEPSEEK_V4_1_FLASH_PRICE`, and its comment, which records the endpoint census of 2026-12-10 and that the gateway does not enforce the bound.
- `src/devops_cli/ai/spend/openrouter_reconcile.py`: the band rule becomes a pure predicate that reads the bound of the price.
- `tests/ai/spend/`: the tests of the field, of the group price and of the three band cases.
- No manifest, CronJob, alert, network policy or setting changes. The rates of the group stay as they are, in this repository and in the gateway config of dan-petty/homelab.

## One Pull Request

The change fits one pull request: three modules under `src/devops_cli/ai/spend/`, their tests, and two spec deltas.

## Feasibility

Confirmed on main at `1695f55c1` (version 0.323.4) against the source, and with the installed package on a temporary data directory. `uv run python` on the two 2026-12-08 Activity rows of the issue, through `summarize_openrouter_models` and a `PricingRegistry`, printed:

```text
deepseek/deepseek-v4.1-flash 0.0663 0.195713 -0.129413 False
deepseek/deepseek-v4.1-flash-1017 5.3267 5.330495 -0.003795 True
```

The first row is out of band (`False`) with the configured cost $0.195713 USD and the billed `usage` $0.0663 USD, and the second row is within band. The gap of the first row is $0.129413 USD against the allowance `max(0.01, 5% of 0.0663)` = $0.01 USD, so the band is the only cause of the failure.

The same run printed the price of the group as 0.3, 1.2 and 0.006 USD per million tokens with the source `builtin:hosted_group_prices`, and the price of the dated group as 0.0784, 0.2352 and 0.002352 USD per million tokens. `_HOSTED_GROUP_PRICES` holds 10 keys and 5 distinct prices, and the comment at `src/devops_cli/ai/spend/pricing.py:69-71` records the rates of the undated group as "the top of what its providers charge". The rule that the issue cites is `abs(difference_usd) <= allowed_diff` at `src/devops_cli/ai/spend/openrouter_reconcile.py:205-221`; `src/devops_cli/commands/ai_cost.py:1167` sets `passed`, and `:1218-1219` raises the exit status 1. The comment of the issue of 2026-12-09 names the same two lines, and it adds that the Activity row of the group also counts the calls of the order-2 deployment of `deepseek-v4.1-flash-1017` (`k8s/llm/gateway/config.yaml:269-287` of dan-petty/homelab at `aff816b`), which carries the same upper-bound rates. A change of the rates would have to change that deployment too.

On 2026-12-10 at 02:52 UTC, `GET https://openrouter.ai/api/v1/models/deepseek/deepseek-v4.1-flash/endpoints` listed fp8 endpoints above the configured rates. `parasail/fast` charged 0.45 and 1.8 USD and `crusoe/fp8/fast` charged 0.58 and 2.4 USD per million prompt and completion tokens. The cache-read rate was 0.0063 USD at `deepinfra/fp8/priority`, 0.0075 USD at `venice/fp8`, 0.008 USD at `inference-net/fp8` and 0.03 USD at `featherless/fp8` per million tokens, against the configured 0.006 USD. The API does not show the data policy of an endpoint, so `data_collection: deny` can remove some of these endpoints from the route. Both deployments of the model in `k8s/llm/gateway/config.yaml` of dan-petty/homelab at `aff816b` (`:269-287`, order 2 of `deepseek-v4.1-flash-1017`, and `:288-308`, the group `deepseek-v4.1-flash`) set only `quantizations: [fp8]` and `data_collection: deny`, and no `provider.max_price`. So the rates are the top of what the endpoints that served the group charged, and no part of the gateway enforces them as a limit.

## Existing Tool Considered

The alternatives check of 2026-12-09 in the body of the issue records the verdict `none`. Its four searches found cluster and cloud spend monitors, such as OpenCost and the AWS billing tools, and no tool compares a per-model configured LLM rate against a billed OpenRouter cost. The one-sided band therefore stays project code in `src/devops_cli/ai/spend/openrouter_reconcile.py`. The written cost is about 4,000 tokens to build the rule and its tests, about 1,000 tokens each year to keep it and repair it, and about 2 hours of elapsed work.

The change deletes no internal code. It adds one field, one pure predicate and their tests.
