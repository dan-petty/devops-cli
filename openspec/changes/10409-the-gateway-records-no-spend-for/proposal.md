# Proposal: #10409

## Why

`devops ai spend reconcile-openrouter` exits 1 on each day that holds a call to the decision model. The decision-model calls use the pass-through route of the gateway, and LiteLLM records no spend for that route. The gateway series of the decision model is therefore zero or absent, and the per-model gateway band check fails, although OpenRouter bills each call at the meter of the model. The issue gives the day 2026-12-16: 149 calls of `typesafe/jev-1.14`, billed 0.0165 USD, gateway spend 0 USD, so the daily Job failed and raised `OpenRouterReconcileJobFailed`. #4296 (closed as completed) recorded the Jev cost in the spend ledger of `devops ai cost`, and it left the gateway metric at zero.

## What Changes

- `devops ai spend reconcile-openrouter` does not apply the gateway band check to the model that `ai.decision_model` names when the gateway records no spend for that model. The check stays for each other model, and for the decision model when the gateway records a nonzero spend for it.
- The billed-versus-configured price band of the decision model stays, so a bill that disagrees with the configured price still fails the day.
- Each model row of the JSON output holds a new field `gateway_check_skipped`, and the text report marks such a row with `[NO GATEWAY RECORD]`.
- The help text of `--tolerance` names the exception of `ai.decision_model`, and the generated `docs/commands/ai.md` holds the new text.

The change alters the exit status and the output of a `devops` command, so it carries a spec delta. It changes no option, manifest, gateway configuration, dependency or setting.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `openrouter-spend-reconcile`: three added requirements and one changed requirement. The decision model without a gateway record passes the gateway check; the gateway check stays for every other model and for a recorded decision model; the report names the skipped check. "Daily reconciliation fails over 5 percent" names the exception.

## Impact

- `src/devops_cli/ai/spend/openrouter_reconcile.py`: `summarize_openrouter_models` and `reconcile_openrouter_spend` take the configured decision model, and `OpenRouterModelReconcile` holds `gateway_check_skipped`.
- `src/devops_cli/commands/ai_cost.py`: the command passes `settings.ai.decision_model`, writes the new JSON field, prints the new text marker, and names the exception in the help of `--tolerance`.
- `docs/commands/ai.md`: the regenerated help text.
- `tests/ai/spend/test_openrouter_reconcile.py`: the tests of the three added requirements and of the changed one.
- CronJob `openrouter-reconcile` (`k8s/devops/cronjob-openrouter-reconcile.yaml`) passes its day when the billed cost of the decision model agrees with the configured price. The totals of the day stay apart, because the gateway metric still records nothing for the pass-through route: a day whose Activity holds only the decision model shows a total difference of 100.00% and exits 0.

## Feasibility

**Premise verdict:** holds

Confirmed on this checkout against `origin/main` (7359cae31) with `uv run python` in the environment of `uv.lock` (uv 0.13.15, Python 3.15):

- The price of the decision model: `PricingRegistry().get_pricing("typesafe/jev-1.14")` returns `prompt_usd_per_million=0.042 completion_usd_per_million=0.0 source='builtin:hosted_group_prices'`, the entry `_JEV_PRICE` (`src/devops_cli/ai/spend/pricing.py:87-91`, key at `:139`). The report of Job `openrouter-reconcile-29957837` (Loki, namespace `devops`) holds the row of 2026-12-16: model `typesafe/jev-1.14`, 395,030 prompt tokens, 10,344 completion tokens, `usage` 0.0165 USD, `configured` 0.0166 USD, `gateway` 0.0000 USD, `[GATEWAY OUT OF BAND]`.
- The gateway check of that day: `summarize_openrouter_models` with one row of `typesafe/jev-1.14` (395,030 prompt tokens, 10,344 completion tokens, `usage` 0.0165 USD) and the gateway spend `{"typesafe/jev-1.14": 0.0}` returns `usage 0.0165 configured 0.0166 within_band True gateway_usd 0.0 gateway_within_band False`. Without a series for the model the result is the same. `_gateway_within_band(0.0165, 0.0, upper_bound=False, tolerance_percent=5.0)` returns `False`, because the floor `max(0.01 USD, 5% of 0.0165 USD)` is 0.01 USD.
- The setting that names the decision model: `ai.decision_model` (`src/devops_cli/config/settings.py:1077`, variable `DEVOPS_CLI_AI_DECISION_MODEL`, `docs/ENV_VARS.md:12`), checked by `_check_decision_model` (`:1176-1184`) with `is_decision_model_name` (`:1056-1064`). It holds `typesafe/jev-1.14` in the documents (`docs/CONFIGURATION.md:237`).
- The command already loads the settings (`src/devops_cli/commands/ai_cost.py:1122`) before it calls `reconcile_openrouter_spend` (`:1152`), so the configured name is at hand with no new read.
- The gateway side is outside this repository: the pass-through route `/v1/systemone` is in `k8s/llm/gateway/config.yaml` of dan-petty/homelab (issue body). The reading of 0 USD for 2026-12-16 comes from the issue and from the Prometheus query `OPENROUTER_PROMQL_QUERY` (`openrouter_reconcile.py:22-29`), which sums `litellm_spend_metric_total{api_provider="openrouter"}`. In the live Prometheus on 2026-12-18, the series of `typesafe/jev-1.14` holds `api_provider` `None` and the value 0, so that query does not read it. This change therefore corrects the reconciliation, as the Proposed design section of the issue asks, and it sets no gateway cost.

## Existing Tool Considered

LiteLLM is the open tool in the path (MIT, https://deps.dev/pypi/litellm, last activity 2026-12-13). The alternatives check in the issue body gives the verdict "partly": LiteLLM can charge a flat `cost_per_request` per pass-through request, or take the cost and the token counts that the target reports in its headers. It cannot price the Jev answer body, it gives no per-model row inside one pass-through request, and it holds no reconciliation check for a route that records nothing. The need of this issue is that last part, which is code of this repository: one exception in the per-model gateway band check.

Cost to build instead: about 20,000 tokens and 2 hours of agent time, as the Proposed design section of the issue estimates; about 1,000 tokens to keep it through a later change of the reconcile code or of `ai.decision_model`, and the existing tests of the module fail when the exception stops, so no repair cost is expected while the gateway records nothing. The cost is low because the change adds one predicate and one report field.

Internal code deleted: none. The change adds one predicate around `_gateway_within_band` and it keeps every other check.

The change fits one pull request.
