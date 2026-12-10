# Design

## Context

- `ModelPricing` (`src/devops_cli/ai/spend/models.py:15-47`) holds the three rates, `source` and `updated_at`, and `calculate_cost` prices a token count.
- `PricingRegistry.get_pricing` (`src/devops_cli/ai/spend/pricing.py:737-776`) returns, in order, a zero price for a local call, an override, and a genai-prices price. The override step is `_get_override_pricing` (`:718-735`), which merges the built-in price of a hosted group from `_HOSTED_GROUP_PRICES` (`:99-112`), the prices of `ai.price_overrides` (`:630-638`) and the prices of `pricing_overrides.json` (`:705-716`), in that order (`:724`).
- `_HOSTED_GROUP_PRICES` holds 10 keys and 5 distinct prices. The comment of the price of `deepseek-v4.1-flash` records its rates as "the top of what its providers charge" (`:69-71`). The comment of the price of `deepseek-v4.1-flash-1017` records the rates of the endpoint `deepinfra/fp8/flex` that the gateway used (`:47-55`). The two Qwen prices record OpenRouter list rates (`:78-91`).
- `summarize_openrouter_models` (`src/devops_cli/ai/spend/openrouter_reconcile.py:153-224`) reads the price of each model (`:182`), prices its tokens (`:200-204`) and compares the result with `abs(difference_usd) <= allowed_diff` (`:205-221`), where `allowed_diff` is `max(0.01 USD, 5% of the billed usage)`.
- `cost_reconcile_openrouter` sets `passed = result.within_tolerance and result.models_within_band` (`src/devops_cli/commands/ai_cost.py:1167`) and raises `typer.Exit(1)` when `passed` is false (`:1218-1219`). The JSON output lists `within_band` of each model (`:1179-1193`). The group `ai spend` is an alias of `ai cost` (`src/devops_cli/commands/ai.py:157-166`), so `devops ai spend reconcile-openrouter` and `devops ai cost reconcile-openrouter` run this one command.

## Goals / Non-Goals

**Goals:**

- `devops ai spend reconcile-openrouter` exits 0 for the 2026-12-08 rows of the issue, whose totals are 2.33% apart.
- A model whose configured cost is lower than its billed cost by more than the allowance still exits 1, which keeps the guard of #4422.
- A price that records an exact rate keeps the two-sided band.

**Non-Goals:**

- The rates of the group stay as they are, in `pricing.py` and in `k8s/llm/gateway/config.yaml` of dan-petty/homelab, also in the order-2 deployment at `:261-279`.
- No change to CronJob `openrouter-reconcile`, to the alert, to the network policy or to the format of the output.
- The allowance `max(0.01 USD, 5% of billed usage)` stays as it is.
- The prices of `deepseek-v4.1-flash-1017` and of the two Qwen trial groups record no bound, so their band stays two-sided: their comments record the rates of a named source and not a ceiling.

## Decisions

- The band of a model whose price records an upper bound is one-sided. A new pure predicate `_within_band(usage_usd, configured_usd, *, upper_bound)` in `openrouter_reconcile.py` returns `difference_usd <= allowed_diff` for an upper-bound price and `abs(difference_usd) <= allowed_diff` otherwise, with the same allowance in both cases, so `summarize_openrouter_models` reads as it does today at `:221`. The 2026-12-08 rows give `-0.129413 <= 0.01` for `deepseek/deepseek-v4.1-flash`, so the model is within band, and `5.3267 - 5.000000 = 0.3267 > 0.266335` for an under-priced ceiling, so that model is out of band.
- The bound is a field of the price: `upper_bound: bool = False` on `ModelPricing`, read from the object that `get_pricing` returns before `calculate_cost` runs. One definition then serves the gateway price and the reconcile check, and a price that a person sets in `ai.price_overrides` or in `pricing_overrides.json` names no bound, so it keeps the two-sided band.
- Only the price of `deepseek-v4.1-flash` records a bound. Its comment says that its rates are the top of what its providers charge, which is the definition of the field. The other 4 built-in prices stay exact, for the reasons of their comments. The census of the 5 prices comes from `uv run python` on `_HOSTED_GROUP_PRICES` during this plan: 10 keys, 5 distinct prices, 1 ceiling.
- The field is part of the model that a command dumps, so `devops ai cost list-pricing --json` (`src/devops_cli/commands/ai_cost.py:964-968`) and the `pricing_overrides.json` of `set-price` (`src/devops_cli/ai/spend/pricing.py:929`) show `upper_bound`. A person can then see which rates are a ceiling, and one model serves the price, the file and the report.
- The tests read the price through `PricingRegistry.get_pricing` and run the command through the `cli` fixture of `tests/ai/spend/test_openrouter_reconcile.py`, with the existing `web` and `dns` fakes. No test imports a private name and no test patches a devops-cli name, as `docs/TESTING.md` requires.

## Rejected alternatives

- Set the rates of the group to the rates of the endpoint that serves it, in `pricing.py:72-77` and in `k8s/llm/gateway/config.yaml:286-298` of dan-petty/homelab. Rejected: the endpoint rates of 2026-12-09 (0.112, 0.336 and 0.00336 USD per million tokens) are 28% to 56% of the ceiling, so the check would fail again as soon as OpenRouter moves the group to an endpoint that is more expensive than these rates, and the change would also edit the gateway config of another repository, including the order-2 deployment at `:261-279` that the issue comment names.
- Widen the allowance of each model. Rejected: the flash row differs by `-0.129413` USD against a billed `0.0663` USD, which is 195% of the billed cost, so an allowance that hides this row also hides a model that a provider under-prices by a factor of 2.
- Keep the band two-sided and lower the rates of the group to the billed cost of the day. Rejected: the price would follow the Activity rows of one day and no longer record a rate, and the gateway would then record a cost that the provider did not bill.
- A set of model names in the reconcile module. Rejected: two lists drift, and the price and the check then disagree. The group appears under 2 names in `_HOSTED_GROUP_PRICES` (`pricing.py:104-105`), the Activity row names it as `deepseek/deepseek-v4.1-flash`, and the normalization at `pricing.py:222-229` resolves all three to one price.
- Parse the `source` string. Rejected: `_HOSTED_GROUP_PRICE_SOURCE` (`pricing.py:46`) is the source of all 5 built-in group prices, so the string cannot tell a ceiling from a measured rate, and a reworded source breaks the parse.
- Hide the field from the dump with `Field(exclude=True)`. Rejected: a person who reads `devops ai cost list-pricing --json` could not tell a ceiling from a measured rate, and the file loader would still accept the key, so the price would read one way in code and another in its output.

## Risks / Trade-offs

- The one-sided band cannot fail a ceiling that is far above every rate that a provider charges. The command prints the billed `usage` and the configured cost of each model, and the totals check still fails a day whose gateway total moves past 5%, so a stale ceiling shows as a large negative difference in the daily output. The comment of the constant names the day that a person read the rates, which is the cue to read them again.
- A person can write `"upper_bound": true` for a model in `pricing_overrides.json` and relax the check of that model. The same file already accepts any rate, so the field changes no limit that the file did not already have.
