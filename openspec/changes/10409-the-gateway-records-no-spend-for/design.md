# Design

## Context

The proposal gives the motivation. This section gives the state that shapes the work.

- The command `devops ai spend reconcile-openrouter` (`src/devops_cli/commands/ai_cost.py:1096-1229`) loads the settings at `:1122` and calls `reconcile_openrouter_spend` at `:1152`. That function (`src/devops_cli/ai/spend/openrouter_reconcile.py:284-328`) reads the gateway spend per model from Prometheus and the Activity rows of the day from OpenRouter, and it hands both to `summarize_openrouter_models` (`:195-281`).
- `summarize_openrouter_models` makes one `OpenRouterModelReconcile` for each model of the Activity rows and for each model that only the gateway holds (`:210-211`). It then calls `_gateway_within_band(usage_usd, model_gateway_usd, upper_bound=..., tolerance_percent=...)` (`:233-238`, the function at `:97-111`). `_gateway_within_band` fails a model when its gateway spend differs from the billed `usage` by more than `max(0.01 USD, tolerance of the billed usage)`; for an upper-bound price the check is one-sided. `OpenRouterReconcileResult.within_tolerance` is `all(entry.gateway_within_band for entry in models)` (`:326`), and the command exits 1 when `within_tolerance` or `models_within_band` is false (`ai_cost.py:1170-1178`, `:1228-1229`).
- A gateway spend of zero fails the check against the billed `0.0165` USD of `typesafe/jev-1.14`: `_gateway_within_band(0.0165, 0.0, upper_bound=False, tolerance_percent=5.0)` returns `False`, because the floor is `0.01` USD and the difference is `0.0165` USD. The price of the model is `_JEV_PRICE` (`pricing.py:87-91`, key `typesafe/jev-1.14` at `:139`): 0.042 USD per million prompt tokens, no completion charge, exact (`upper_bound=False`).
- `ai.decision_model` (`src/devops_cli/config/settings.py:1077`, variable `DEVOPS_CLI_AI_DECISION_MODEL`) names the decision model. `_check_decision_model` (`:1176-1184`) refuses each name that `is_decision_model_name` (`:1056-1064`) rejects, so the setting holds a System One model name or a prefixed form of one, such as `typesafe/jev-1.14`, `typesafe/jev-1.15`, `system-one:jev-1.15` or `litellm:typesafe/jev-1.14`.
- `PricingRegistry._get_override_pricing` compares the model name in lower case (`pricing.py:755`), and the built-in keys of `_HOSTED_GROUP_PRICES` are lower case (`:128-141`).
- CronJob `openrouter-reconcile` (`k8s/devops/cronjob-openrouter-reconcile.yaml:61-63`) runs the command with `DEVOPS_CLI_CONFIG` (`:71`) mounted from ConfigMap `devops-cli-config` (`:121`). `k8s/devops/configmap.yaml` holds that ConfigMap, Argo CD application `devops` applies it, and it sets `decision_model: typesafe/jev-1.14` (`kubectl get configmap devops-cli-config -n devops -o yaml`, 2026-12-18).
- The gateway route `/v1/systemone` is in `k8s/llm/gateway/config.yaml` of dan-petty/homelab (issue body). This repository holds no copy of it.
- The report of Job `openrouter-reconcile-29957837` (Loki, namespace `devops`) names the model of 2026-12-16 `typesafe/jev-1.14`: 395,030 prompt tokens, 10,344 completion tokens, `usage` 0.0165 USD, `configured` 0.0166 USD, `gateway` 0.0000 USD.
- The live series `litellm_spend_metric_total{model="typesafe/jev-1.14"}` holds `api_provider` `None` and the value 0 (Prometheus, 2026-12-18). `OPENROUTER_PROMQL_QUERY` (`openrouter_reconcile.py:22-29`) selects `api_provider="openrouter"`, so it does not read that series.

## Goals / Non-Goals

- Goal: the day passes when the configured decision model has no gateway record and its billed cost agrees with its configured price.
- Goal: each other model, and the decision model with a recorded gateway spend, keeps the present check with no change.
- Non-goal: make the gateway record a spend for the pass-through route, or put a cost on that route.
- Non-goal: correct the total difference of a day. `gateway_usd` and `activity_usd` stay as they are.

## Decisions

### D1. One predicate around the gateway band check

`src/devops_cli/ai/spend/openrouter_reconcile.py`:

- `decision_model_names(decision_model: str) -> frozenset[str]`: the model names of the configured decision model. `name = decision_model.strip().lower()`. An empty `name` gives an empty set, so an empty `ai.decision_model` exempts no model. When `name.partition(":")` finds a prefix in `CONST_AI_GATEWAY_URL_SETTINGS` (`src/devops_cli/config/constants.py:3812`, which holds `litellm`) and a non-empty target, the set holds `name` and the target; else it holds `name`.
  - Proof of the target: `_model_prefix_and_target("litellm:typesafe/jev-1.14", AIConfig())` returns `('litellm', 'typesafe/jev-1.14')` (`pydantic_ai_bridge.py:52-72`), and `_resolve_remote_provider_endpoint` returns `openai-chat:typesafe/jev-1.14` with the gateway URL (`:93`), so the gateway sees the target as the model name.
  - Proof of the lower case: `pricing.py:755`.
- `_gateway_check_applies(model_name: str, *, gateway_usd: float, decision_models: frozenset[str]) -> bool`: returns `False` only when `gateway_usd == 0.0` and `model_name.strip().lower() in decision_models`. Each other case returns `True`.
- `summarize_openrouter_models` takes the keyword-only argument `decision_model: str = ""` and builds `decision_models = decision_model_names(decision_model)` once, before its loop. For each model it sets `gateway_check_skipped = not _gateway_check_applies(model_name, gateway_usd=model_gateway_usd, decision_models=decision_models)` and `gateway_within_band = True` when the check is skipped, else the result of the present `_gateway_within_band` call. Both `OpenRouterModelReconcile` constructions (`:240-254` and `:263-279`) pass the new field.
- `OpenRouterModelReconcile` (`:36-51`) gets `gateway_check_skipped: bool = False` after `gateway_within_band`.
- `reconcile_openrouter_spend` takes `decision_model: str = ""` and gives it to `summarize_openrouter_models`. `within_tolerance` keeps the expression of `:326`, so a skipped check counts as a check within band.
- The default `""` of both arguments keeps each existing caller and test unchanged.

The two helpers are the whole condition: a test of the module can assert the rule, and the McCabe count of `summarize_openrouter_models` stays at its present value because the new code is two calls.

### D2. The command passes the setting and reports the skip

`src/devops_cli/commands/ai_cost.py`:

- `cost_reconcile_openrouter` passes `decision_model=settings.ai.decision_model` to `reconcile_openrouter_spend` at `:1152`. It already loaded the settings at `:1122`.
- The JSON row of each model holds `"gateway_check_skipped": entry.gateway_check_skipped` beside `"gateway_within_band"` (`:1195`).
- A module-level helper `_gateway_note(entry: OpenRouterModelReconcile) -> str` replaces the expression at `:1211`: it returns `" [NO GATEWAY RECORD]"` when `entry.gateway_check_skipped` is true, `" [GATEWAY OUT OF BAND]"` when `entry.gateway_within_band` is false, and `""` otherwise. The three cases are closed, so the helper is a small table or a `match` over the two flags (`CONTRIBUTING.md`, "For a closed set of cases").
- The help of `--tolerance` (`:1108`) reads: `Allowed percentage difference of the gateway spend of each model before exiting 1. The model of ai.decision_model skips the check when the gateway records no spend for it.`
- The change of the help text is a change of a message under `src/devops_cli/commands/`, so the pull request runs `uv run devops docs generate` and commits `docs/commands/ai.md`.

### D3. What the rule reads and what it does not

- The rule reads the model name of each row of the report, which is the `model` of the Activity row and the `model` label of the Prometheus series (`:128-130`, `:207-209`). A model name that matches neither name of D1 keeps the check.
- The rule reads the gateway spend after the sum of `_extract_model_spend` (`:114-131`) and the `.get(model_name, 0.0)` of `:232`, so no series for the model and a series with the value `0` are the same zero spend.
- The rule does not read the price of the model. An unpriced decision model passes both bands as it does today (`within_band=True` at `:251`), and a priced one keeps its billed-versus-configured band.
- The rule does not change the totals. A day that holds only decision-model calls reports `gateway_usd` `0`, `activity_usd` above zero, `difference_percent` `100.0` and exit 0.

## Risks / Trade-offs

- A day whose only traffic is the decision model exits 0 with a total difference of 100% in the summary line. → The model line marks `[NO GATEWAY RECORD]` and the JSON row holds `gateway_check_skipped` true, so the report shows why the day passed. No alert reads the total difference; the exit status of the command is what raises `OpenRouterReconcileJobFailed`.
- An Activity row of another slug, such as a dated snapshot, keeps the check, and the daily Job fails. → The row of 2026-12-16 holds `typesafe/jev-1.14`, the value of `ai.decision_model`, and the failing report names each new slug.
- A registered decision model with a real gateway shortfall is not caught while the query reads a gateway spend of exactly zero. That state is what the pass-through route gives for each day, and the billed-versus-configured band still catches a price mismatch. → The check does not come back by itself: a spend that LiteLLM records under `api_provider` `None` stays outside `OPENROUTER_PROMQL_QUERY`. A change of the gateway that records a spend for the route must also make the query read that series.

## Migration Plan

None. No manifest, setting, schema or stored data changes. The CronJob runs the new image of the next release, and it needs no new environment variable.

## Open Questions

None.

## Rejected alternatives

- **Set a flat `cost_per_request` on the pass-through route of the gateway.** The route is in `k8s/llm/gateway/config.yaml` of dan-petty/homelab, which this repository does not hold (issue body), so no pull request here can set it. A flat charge also disagrees with the metered price of the model (`pricing.py:87-91`, 0.042 USD per million prompt tokens), and the alternatives check of the issue records that LiteLLM cannot price the Jev answer body. The gateway band would then fail each day whose mean call size moves. The reconciliation would also not read that spend while the series holds `api_provider` `None`.
- **Exempt each model with a zero gateway spend, whatever `ai.decision_model` names.** The case `only-openrouter-bills-it` of `tests/ai/spend/test_openrouter_reconcile.py:771-797` gives the gateway spend `{FLASH: "1.9050"}` against the two billed rows of 2026-12-10 and requires `(1, ["deepseek/deepseek-v4.1-flash-1214"])`. The exemption would hide a route that stops recording spend, which is the guard of #6165.
- **Exempt the configured decision model also when the gateway records a spend.** A day with 11,904,762 prompt tokens of `typesafe/jev-1.14` billed `0.50` USD and 0.40 USD in the gateway (`_gateway_within_band(0.50, 0.40, upper_bound=False, tolerance_percent=5.0)` returns `False`) would then pass, and no check would report the shortfall of a recorded route.
- **Hardcode `typesafe/jev-1.14`.** `ai.decision_model` names the decision model (`settings.py:1077`), and `is_decision_model_name` (`:1056-1064`) accepts each Jev version, for example `typesafe/jev-1.15` and `system-one:jev-1.15`. A renamed decision model would get no exemption, and the day would fail again for no cause in the report.
- **Decide the exception in the command and keep `summarize_openrouter_models` as it is.** The report field, the predicate and the name rule would then live in the command layer, and a test of `summarize_openrouter_models` could not assert the rule that the capability states. The module holds the per-model check today (`openrouter_reconcile.py:233-238`), so the exception stays with it.
