# Proposal: The price of the dated DeepSeek group is a bound that the gateway enforces

## Why

Issue #10043. The Job `openrouter-reconcile-29956397` failed for the data day 2026-12-15. The model `deepseek/deepseek-v4.1-flash-1214` billed `usage` 3.5938 USD against a configured cost of 2.8116 USD. That is 0.7822 USD (28%) more, and the allowance is 0.1797 USD. The gateway recorded 2.8145 USD for the model, which is 0.7793 USD less than the billed cost. So the band check and the gateway check both fail, and `OpenRouterReconcileJobFailed` fires. Nine endpoints served the model on that day: `cohere/fp8`, `deepinfra/fp8`, `featherless/fp8`, `inference-net/fp8`, `inference-net/fp8/us`, `makora/fp8`, `morph/fp8`, `stepfun/fp8` and `tenstorrent/fp8`.

The price of the group assumes one endpoint. `_DEEPSEEK_V4_1_FLASH_1214_PRICE` holds 0.0784, 0.2352 and 0.002352 USD per million prompt, completion and cache-read tokens. These are the rates of `deepinfra/fp8/flex` in the endpoint list of the snapshot `deepseek-v4.1-flash-1017`. #10194 and dan-petty/homelab#1511 renamed that snapshot to `deepseek-v4.1-flash-1214` and kept the rates. The `-1214` snapshot exists since 2026-12-14, and its endpoint list holds no flex endpoint. The order-1 deployment of the group sets `quantizations: [fp8]` and `data_collection: deny`, and it sets no price bound. So OpenRouter sends a call to any matching endpoint, and the billed cost has no ceiling.

## What Changes

- The built-in price of the group `deepseek-v4.1-flash-1214` becomes an upper bound at 0.1 USD for prompt tokens, 0.5 USD for completion tokens and 0.007 USD for cache-read tokens, per million tokens. The first two rates are the `provider.max_price` that the order-1 deployment sets in `k8s/llm/gateway/config.yaml` of dan-petty/homelab (dan-petty/homelab#1539), and OpenRouter enforces them. The third rate is the highest cache-read rate of the endpoints inside that bound. `max_price` has no cache-read field, so nothing enforces that rate, and `reconcile-openrouter` stays the check of it.
- The route key `openrouter/deepseek/deepseek-v4.1-flash-1214:floor` keeps the old exact rates in a price of its own, so a record of that route keeps its price.
- The comment of the price states where the old rates came from, the bound and the census that gives it. It no longer says that the rates were measured on the `-1214` endpoint list.
- The tests that used the dated group as an exact price use `qwen/qwen3.8-flash`, which has an exact price. New tests hold the bound and the rows of 2026-12-15.
- The spec deltas record the rule. `ai-spend-pricing` changes the price of the dated group and the scenarios that read its cost. `openrouter-spend-reconcile` moves its exact-price scenarios to an exact-price group and adds the rows of 2026-12-15.

The price of a group is a rate that a consumer observes in the spend ledger, the metrics and the reconcile command, so this change carries spec deltas.

## Capabilities

### New Capabilities

None. Both capabilities exist.

### Modified Capabilities

- `ai-spend-pricing`: the built-in price of `deepseek-v4.1-flash-1214` records an upper bound and the rates of the gateway bound.
- `openrouter-spend-reconcile`: the day of 2026-12-15 passes for the dated group, and the scenarios of an exact price name an exact-price group.

## Impact

- `src/devops_cli/ai/spend/pricing.py`: the price of the dated group, one price for the route `:floor`, and their comments.
- `tests/ai/spend/`, `tests/ai/client/`: the tests that read the cost of the dated group, and the reconcile tests that used it as the exact price.
- `openspec/specs/ai-spend-pricing/spec.md` and `openspec/specs/openrouter-spend-reconcile/spec.md`: the modified requirements, written by the archive.
- No command, option, manifest, CronJob, alert or setting of this repository changes. The gateway config changes in dan-petty/homelab (dan-petty/homelab#1539).
- The change deletes no internal code.

## One Pull Request

The change fits one pull request in this repository: one module, its tests and two spec deltas. The companion change of dan-petty/homelab is a second pull request in the other repository, because the gateway config is there.

## Feasibility

Confirmed on main at `e7a4d9dc5` and with the Job log of the issue (read-only `kubectl`), the public OpenRouter API, the OpenRouter documentation and LiteLLM 1.113.5.

The failure reproduces on the base. `summarize_openrouter_models` with a `PricingRegistry` on an empty data directory and the one Activity row of the Job log (139,985,055 prompt tokens, 124,946,399 of them cached, 5,691,777 completion tokens, `usage` 3.5938) and the gateway spend 2.8145 printed `model usage configured difference within_band gateway gateway_within_band`:

```text
deepseek/deepseek-v4.1-flash-1214 3.5938 2.8116 0.7822 False 2.8145 False
```

The same tokens at the rates of `deepinfra/fp8/flex` give 2.8116 USD, so the configured cost is the old rates and nothing else. The row of `deepseek/deepseek-v4.1-flash-1017` of the same day (83,369,079 prompt tokens, 78,365,568 of them cached, 2,552,811 completion tokens) costs 1.1770 USD at those rates, against a billed `usage` of 1.1755 USD. That is 0.13% apart, so the rates are exact for `-1017` and are wrong for `-1214`. The field `created` of `GET /api/v1/models/deepseek/deepseek-v4.1-flash-1214/endpoints` is 1797250980, which is 2026-12-14T12:23:00Z.

The endpoint list of `-1214` on 2026-12-16 holds 44 endpoints at 03:50 UTC, and 16 of them have fp8 weights. The command `curl -s https://openrouter.ai/api/v1/models/deepseek/deepseek-v4.1-flash-1214/endpoints | jq '[.data.endpoints[] | select(.quantization=="fp8")] | length'` prints 16, and `jq '.data.endpoints | length'` prints 44. No endpoint is `deepinfra/fp8/flex`, and the list of `-1017` holds it at 0.0784, 0.2352 and 0.002352 USD. Of the 16 fp8 endpoints, only `tenstorrent/fp8` (0.05 and 0.2 USD) charges at or below the old prompt and completion rates. At the token mix of the Job log, one day costs from 2.015 USD (`tenstorrent/fp8`) to 24.433 USD (`morph/fast`) at the rates of the 16 endpoints. The nine endpoints that charge 0.1 USD or less for prompt tokens are the nine that served the group on 2026-12-15, and their day costs 2.015 to 5.294 USD, so the billed 3.5938 USD lies inside that range.

The OpenRouter guide Provider Routing, section Max Price, gives `provider.max_price` the fields `prompt`, `completion`, `request` and `image`: the value `{"prompt": 1, "completion": 2}` routes "to any provider with a price of `<= $1/m` prompt tokens, and `<= $2/m` completion tokens or less". The same guide says that `max_price` "will prevent your request from running if the price is not available". The guide names no cache-read field and no status code for a call that no endpoint can serve inside the bound. Both stay open, and a live call needs the OpenRouter key, which an agent does not read.

LiteLLM 1.113.5, run as the pinned gateway image runs it, with `router_settings` and the three DeepSeek deployments of the committed config and a local mock for OpenRouter, sent this body for one call to `deepseek-v4.1-flash-1214`: `{'quantizations': ['fp8'], 'data_collection': 'deny', 'max_price': {'prompt': 0.1, 'completion': 0.5}}`. It priced the call of 1,000,000 prompt tokens, 900,000 of them cached, and 100,000 completion tokens at 0.0663 USD, which is the cost of the new rates. When the mock answered the call to order 1 with 404, the router sent the same call to `deepseek/deepseek-v4.1-flash` (order 2), and the next call went to order 2 only. So the bound reaches OpenRouter, the gateway records the bound as the price, and a refused call falls to order 2.

## Existing Tool Considered

OpenRouter `provider.max_price` and LiteLLM `extra_body` already cover the need to bound the price that the gateway pays, and `devops ai cost reconcile-openrouter` already compares the billed cost with the configured cost. The tool that enforces the bound is OpenRouter. This change builds no new check: it changes the rates and the bound flag of one built-in price and the tests of it. The written cost is about 9,000 tokens to change the price and re-base the tests, about 1,000 tokens each year to keep the rates, and about 3 hours of elapsed time. The change deletes no internal code.
