# Proposal: #9548

## Why

`devops ai spend reconcile-openrouter` exits 1 on a day with low spend and many new gateway spend series (#9548). The query at `src/devops_cli/ai/spend/openrouter_reconcile.py:22-24` reads the day spend as `sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))`. `increase()` uses the first sample of a series as its baseline, so the spend that the series holds in that sample is missing. LiteLLM starts a spend series at the first call of a new label set, and Alloy scrapes the gateway `/metrics`, so a new series gets no zero sample (`docs/TELEMETRY.md:76`: "The `/metrics` scrape gets no such sample."). This is the gap that #9405 named and left open.

On data day 2026-12-11 the gateway pod rolled, 17 of the 23 spend series of the day were new, and the gateway spend of `deepseek/deepseek-v4.1-flash-1017` was 0.7768 USD against 0.8422 USD billed. That is 7.8% below the bill, and the band of the model is max(0.01 USD, 5%) = 0.0421 USD, so the shortfall of 0.0654 USD failed the check and the CronJob `openrouter-reconcile` failed with `BackoffLimitExceeded`. The gateway records the spend correctly: with the first value of each new series counted, the same model reads 0.8419 USD, which is 0.04% below the bill.

## What Changes

- The gateway query adds the first value of each series that starts in the day to the increase of its deltas:

```promql
sum by (model) (increase(M[1d]))
+ (
  sum by (model) (min_over_time(M[1d]) unless last_over_time(M[1d] offset 1d))
  or sum by (model) (increase(M[1d])) * 0
)
```

  with `M` = `litellm_spend_metric_total{api_provider="openrouter"}`.
- `min_over_time` of a series that starts in the day and rises is its first value. `last_over_time(M[1d] offset 1d)` names the series that existed in the day before, so an old series with no recent sample is not new. The `or ... * 0` arm keeps a model that has no new series in the day, because `+` drops a model that only one side of the addition holds.
- The per-model band and the tolerance stay at max(0.01 USD, 5% of the billed spend). The change adds no setting and no dependency.
- The tests prove the recorded query and the two cases of 2026-12-11: the value 0.8419 USD passes, and the value 0.7768 USD of the old query still fails.
- The change carries a spec delta because the command sends another query and reads another gateway spend, which a consumer observes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `openrouter-spend-reconcile`: "Gateway spend of the day" names the new query and its parts; "Daily reconciliation passes within 5 percent" gains the low-spend day of 2026-12-11; "The gateway check is one-sided for an upper-bound price" gains the shortfall of 0.7768 USD against 0.8422 USD billed.

## Impact

- `OPENROUTER_PROMQL_QUERY` at `src/devops_cli/ai/spend/openrouter_reconcile.py:22-24` holds the longer query. It is defined once and read at 3 places: `src/devops_cli/ai/spend/openrouter_reconcile.py:139`, `src/devops_cli/commands/ai_cost.py:26` and `src/devops_cli/commands/ai_cost.py:1130`. The `--dry-run` plan of the command shows the longer query.
- `tests/ai/spend/test_openrouter_reconcile.py` changes: the test of the recorded query, and 2 new tests.
- The CronJob `openrouter-reconcile` passes for data day 2026-12-11 and still fails on a real shortfall. No manifest changes.
- No message, option or document changes, so no generated document changes.
- The 3 dashboards `k8s/devops/dashboards/ai-spend.json`, `devops-ai-rag.json` and `roadmap-pipeline.json` hold 15 target expressions over `litellm_spend_metric_total`, which count low the same way. The item excludes them, and they stay as they are.
- Fits one pull request.

## Feasibility

The premise holds against the code and the version of Prometheus that the cluster runs:

- The gap is in the code: `src/devops_cli/ai/spend/openrouter_reconcile.py:22-24` reads `increase()` alone, and `docs/TELEMETRY.md:76` states that the `/metrics` scrape gets no zero sample.
- The expression parses in Prometheus 3.17.0: `promtool check rules` on a recording rule that holds the query of What Changes prints `SUCCESS: 1 rules found` (`promtool, version 3.17.0`).
- The arithmetic holds. A `promtool test rules` probe with 3 series of `litellm_spend_metric_total{api_provider="openrouter"}` (one present on both days, one that starts in the day at the value 5, one with a gap of more than 5 minutes before the day) gives `{model="m1"} 1.44E+03, {model="m2"} 1.3865E+03, {model="m3"} 1.3805E+03`. The increase of `m2` alone is 1381.5, so the term adds its first value 5. Without the `or ... * 0` arm the result is `{model="m2"} 1.3865E+03` only, so the other 2 models drop. With `M offset 1d` in place of `last_over_time(M[1d] offset 1d)` the value of `m3` is `2.8805E+03`, so its whole total counts as new.
- The day data holds. `summarize_openrouter_models` with the 2026-12-11 rows and the gateway spend 0.7768 USD marks `deepseek/deepseek-v4.1-flash-1017` as `gateway_within_band` false; with 0.8419 USD it is true. The same rows give the configured costs 0.84346 USD and 0.274022 USD, which the log of the item shows as 0.8435 USD and 0.2740 USD.
- The release gap holds: `git log v0.335.0..v0.338.0 -- src/devops_cli/ai/spend/ src/devops_cli/commands/ai_cost.py` prints nothing, so the current release fails the same way.
- Not confirmed here: the live figures 0.7768, 0.8419 and 0.8422 come from the run of the item, and this plan reads no cluster Prometheus. The post-release check in `tasks.md` measures them again.
- The item rejects `first_over_time` as experimental. `promtool` 3.17.0 evaluates it with no experimental flag and refuses `mad_over_time`, `sort_by_label` and `ts_of_max_over_time` with `is not enabled`, so the function is stable in the version of the cluster. This plan keeps `min_over_time`, whose figures the item measured on 4 days; `design.md` records the decision.

## Existing Tool Considered

Prometheus PromQL covers the need, and the reconcile already uses it. The change adds no library and waits for no Alloy feature. It deletes no internal code: it edits one constant and the tests that read it. The item records the cost of the change: about 15k tokens and 1 hour.
