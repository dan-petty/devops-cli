# Design

## Context

See `proposal.md` - Why.

- `OPENROUTER_PROMQL_QUERY` (`src/devops_cli/ai/spend/openrouter_reconcile.py:22-24`) is one string. `gateway_openrouter_spend` (`:129-140`) sends it at 00:00:00Z of the next day (`evaluation_timestamp`, `:67-70`), and `_extract_model_spend` (`:109-126`) sums the vector by `model`.
- The band and the tolerance are constants at `:26-28`, and `_gateway_within_band` (`:92-106`) applies them. The change leaves both alone.
- `tests/ai/spend/test_openrouter_reconcile.py:68-98` spells the query and asserts it, `_prometheus_by_model` (`:28-39`) answers a fake Prometheus, and `_reconcile_day` (`:537-561`) runs `devops ai spend reconcile-openrouter` against a fake Prometheus and a fake activity endpoint.
- The item records Prometheus 3.17.0 and Alloy 1.22.0, and `promtool --version` on this tree prints `promtool, version 3.17.0`. Prometheus writes a zero sample at the start time of its own scrapes only, so a series that Alloy scrapes from the gateway `/metrics` starts at the spend of its first calls (`docs/TELEMETRY.md:73-77`).
- `increase()` over a scrape series therefore misses that first value, and the item measured the gap: 0.0677 USD of 0.8435 USD for `deepseek/deepseek-v4.1-flash-1017` on 2026-12-11, and 1.8% to 3.5% on the 3 days before.
- The counter resets inside one gateway process (#9405), the 3 dashboards over the same metric, and the residual gap after the fix stay out of scope (see Non-Goals).

## Goals / Non-Goals

Goals:

- The gateway spend of a model includes the first value of each series that starts in the day.
- A model with no new series in the day keeps its increase.
- An old series with no recent sample does not count as new.
- A real gateway shortfall still fails the check of #6165.

Non-Goals:

- The 3 dashboards `k8s/devops/dashboards/ai-spend.json`, `devops-ai-rag.json` and `roadmap-pipeline.json` hold 15 target expressions over `litellm_spend_metric_total`, and their fixture files under `tests/fixtures/dashboard_queries/` hold the same queries. They count low by 1% to 8% each day, and the item names this change for the reconcile query only.
- The cause of the counter resets inside one gateway process (#9405).
- The residual gap of 0.8% to 1.6% after the fix on high-volume days, which stays inside the band.
- A looser tolerance. The 5% band stays.

## Decisions

### 1. The query adds the first value of each new series, and the band keeps its size

`OPENROUTER_PROMQL_QUERY` becomes this literal. The 6 strings join to one query of 361 characters:

```python
OPENROUTER_PROMQL_QUERY: Final[str] = (
    'sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))'
    " + ("
    'sum by (model) (min_over_time(litellm_spend_metric_total{api_provider="openrouter"}[1d])'
    ' unless last_over_time(litellm_spend_metric_total{api_provider="openrouter"}[1d] offset 1d))'
    ' or sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d])) * 0'
    ")"
)
```

The joined text is:

```
sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d])) + (sum by (model) (min_over_time(litellm_spend_metric_total{api_provider="openrouter"}[1d]) unless last_over_time(litellm_spend_metric_total{api_provider="openrouter"}[1d] offset 1d)) or sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d])) * 0)
```

`uv run ruff format --check` and `uv run ruff check` accept the literal as it stands (probe on a copy of the file), and `promtool check rules` accepts the expression (`SUCCESS: 1 rules found`, `promtool, version 3.17.0`).

Each part has a job, and each job has a probe. One file proves all of them, and `promtool test rules probe-9548.yaml` prints the values below. The 5 series are at an interval of 1 minute with an evaluation at 2 days: `m1` on both days, `m2` that starts in the day at the value 5, `m3` whose last sample before the day is 10 minutes older than the day start, `m4` with one sample in the day, and `m5` that starts in the day and resets. The block gives the series and the form of each case; the 5 cases differ only in their `expr`, and each expects `{model="probe"} 0`, so `promtool` prints the value that it found:

```yaml
evaluation_interval: 1m
tests:
  - interval: 1m
    input_series:
      - series: 'litellm_spend_metric_total{api_provider="openrouter",model="m1"}'
        values: '0+1x2880'
      - series: 'litellm_spend_metric_total{api_provider="openrouter",model="m2"}'
        values: '_x1499 5+1x1380'
      - series: 'litellm_spend_metric_total{api_provider="openrouter",model="m3"}'
        values: '0+1x1430 _x69 1500+1x1380'
      - series: 'litellm_spend_metric_total{api_provider="openrouter",model="m4"}'
        values: '_x1999 7'
      - series: 'litellm_spend_metric_total{api_provider="openrouter",model="m5"}'
        values: '_x1499 5+1x5 0+1x5 _x1364 3'
    promql_expr_test:
      - expr: sum by (model) (increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))
        eval_time: 48h
        exp_samples: [{labels: '{model="probe"}', value: 0}]
```

The probe holds 5 cases, each one an expression of this decision:

- The whole query: `{model="m1"} 1.44E+03, {model="m2"} 1.3865E+03, {model="m3"} 1.3805E+03, {model="m5"} 1.3604651162790699E+01`.
- `sum by (model) (increase(M[1d]))` alone gives `{model="m2"} 1.3815E+03`, so the first-value term adds 5, the first sample of `m2`. This is the gap of the item.
- The whole query without the `or ... * 0` arm gives `{model="m2"} 1.3865E+03, {model="m5"} 1.3604651162790699E+01` only: `m1` and `m3` drop, because `+` matches on both sides.
- The whole query with `M offset 1d` in place of `last_over_time(M[1d] offset 1d)` gives `{model="m3"} 2.8805E+03`, so the whole total of `m3` counts as new, although the series existed in the day before. This is the trap of #2505.
- `min_over_time(M{model="m5"}[1d])` gives `0`, so the first value 5 of the resetting series `m5` is not added (decision 2).
- `sum by (model)` on each side matches the addition on `model` alone, so the `pod`, `end_user`, `repo`, `service_tier` and `team` labels of a series do not split a model.

Nothing else in the module changes. `gateway_openrouter_spend` reads the answer as it does now, `_extract_model_spend` sums the vector by `model`, and `src/devops_cli/commands/ai_cost.py` prints the same lines with the same `[GATEWAY OUT OF BAND]` note.

The tests, in `tests/ai/spend/test_openrouter_reconcile.py`:

- `test_gateway_spend_reads_prometheus_at_next_utc_midnight` (`:68-98`) spells the new query in the expected value of its tuple and keeps the assertions of the time `2026-11-18T00:00:00Z` and of the 2 values. It fails on the base tree, which sends the old query.
- `test_the_low_spend_day_of_2026_12_11_passes`: the 2 Activity rows of the issue for `2026-12-11` (the token counts and the `usage` of the log: `deepseek/deepseek-v4.1-flash` prompt 2,056,222, cached 1,571,840, completion 99,397 and `usage` 0.0916; `deepseek/deepseek-v4.1-flash-1017` prompt 27,834,245, cached 23,593,088, completion 1,936,489 and `usage` 0.8422), with the fake Prometheus at `{FLASH: "0.1283", DATED: "0.8419"}`. It expects exit 0 and `gateway_within_band` true for `deepseek/deepseek-v4.1-flash-1017` in the JSON that `_reconcile_day` returns. Those token counts give the configured costs 0.274022 USD and 0.84346 USD (`PricingRegistry`, checked on this tree), so the cost band passes as it did in the run of the issue.
- `test_the_shortfall_of_2026_12_11_still_fails`: the same rows with the fake Prometheus at `{FLASH: "0.1283", DATED: "0.7768"}`. It expects exit 1 and `gateway_within_band` false for `deepseek/deepseek-v4.1-flash-1017` in the same JSON. `summarize_openrouter_models` marks that model `gateway_within_band` false for 0.7768 USD and true for 0.8419 USD (checked on this tree).

Both new tests use `_prometheus_by_model` and `_reconcile_day`, so they reach no network and no cluster. `_reconcile_day` runs the command with `--format json`, so the tests assert the `gateway_within_band` field and not the `[GATEWAY OUT OF BAND]` text. The existing test at `tests/ai/spend/test_openrouter_reconcile.py:776-806` covers that text in text mode.

### 2. Keep `min_over_time`, and not `first_over_time`

The item rejects `first_over_time` because it calls that function experimental. That reason does not hold on Prometheus 3.17.0: `promtool test rules` evaluates `first_over_time(probe_metric[5m])` and returns a value with no experimental flag, and it refuses `mad_over_time`, `sort_by_label` and `ts_of_max_over_time` with `parse error: function "..." is not enabled`. So the gate is on, and `first_over_time` is stable in the version of the cluster.

The plan keeps `min_over_time` for 2 reasons. The item measured it on 4 data days (2026-12-08 5.2854 against 5.3267 USD billed, 2026-12-09 3.9032 against 3.9485, 2026-12-10 4.4498 against 4.5202, 2026-12-11 0.8419 against 0.8422), and a series that starts in the day and rises gives the same value from both functions, so `first_over_time` buys no measured gain here. A change of the function would also leave the measured figures of the item unproven for the query that ships.

The cost of that choice is one case: a series that starts in the day and then resets inside the day. The probe over `m5` (`_x1499 5+1x5 0+1x5 _x1364 3`) gives `min_over_time` 0, and the whole query gives `{model="m5"} 1.3604651162790699E+01`, which is its `increase()` alone: the first value 5 is not added. That case needs a reset of a series that is new on the same day, which #9405 owns, and the item leaves the resets out of scope. A later item that takes `first_over_time` closes it.

### 3. The band, the tolerance and the message keep their size and their text

`_gateway_within_band` (`:92-106`) and the constants `DEFAULT_OPENROUTER_MODEL_MIN_DIFF_USD` 0.01, `DEFAULT_OPENROUTER_MODEL_TOLERANCE_PERCENT` 5.0 and `DEFAULT_OPENROUTER_MODEL_BAND_PERCENT` 5.0 stay as they are. The fix adds spend to the gateway side only, so a looser band would hide the defect that #6165 guards. The shortfall test of decision 1 is the guard: 0.7768 USD against 0.8422 USD billed is 0.0654 USD below, past the band of 0.0421 USD, and it exits 1.

## Risks / Trade-offs

- **A model whose only series holds one sample in the day drops out of the answer.** `increase()` drops a series with one sample, so the left side of the addition holds no series for that model, and the `or ... * 0` arm holds none either. The probe holds the series `m4` with one sample in the day, and the whole query returns `m1`, `m2`, `m3` and `m5` only. The check then fails with exit 1 and names the model, when OpenRouter bills it, so the fault is visible in the Job log and not silent. No measured day of the item holds such a series (23 series over 2 models on 2026-12-11). → A later item can keep the model with a second `or` arm on the left side; this item does not add one.
- **`min_over_time` loses the first value of a new series that also resets in the day.** See decision 2. → The case stays with #9405, and the measured days stay inside the band.
- **The query grows to 361 characters, and the `--dry-run` plan prints it in a URL.** → Prometheus accepts a long `query` parameter, and the command already builds that URL (`src/devops_cli/commands/ai_cost.py:1130`). No test reads a length.
- **The first value of a series that starts before 00:00:00Z of the day counts in its increase, not in the first-value term.** → That is the intent: the term covers the series that the day creates, and `last_over_time` with the offset keeps an older series out of it.
- **The live figures come from the item, and this plan reads no cluster Prometheus.** → The post-release check in `tasks.md` measures the command again on data day 2026-12-11.

## Rejected alternatives

- **The `(last_over_time(M[1d]) unless last_over_time(M[1d] offset 1d)) or increase(M[1d])` pattern of #2505.** It reads the last value of a new series, not its first. The probe gives `last_over_time(M{model="m5"}[1d])` = `3` for a series that resets in the day, against its `increase()` of `1.3604651162790699E+01`, so a reset loses the whole spend before it. The item measured that pattern at 0.31 USD against 0.84 USD billed on the real data of 2026-12-11.
- **`M offset 1d` in place of `last_over_time(M[1d] offset 1d)`.** The 5-minute lookback of an instant selector does not reach a sample that is older, so an old series looks new and its whole total counts. The probe gives `{model="m3"} 2.8805E+03` against `1.3805E+03` for `last_over_time`.
- **A zero sample at the creation of a series in Alloy.** The `prometheus.scrape` writer of that sample is experimental, and the live Alloy runs at the stability level `generally-available` (the item's environment diagnostics). The Alloy configuration lives in the environment tree and not in this repository, so this plan does not re-prove it; the change touches no manifest.
- **`first_over_time`.** It is stable in Prometheus 3.17.0 (decision 2), so the item's reason against it does not hold. It would ship a query whose figures no measured day covers, and it closes one case only (a new series that also resets in the day). Decision 2 keeps `min_over_time` and names that case.
- **A tolerance above 5 percent, or a floor above 0.01 USD.** The shortfall of 2026-12-11 is 0.0654 USD against a band of 0.0421 USD. A band of 8% would pass it, and it would also pass a real gateway shortfall of 7.8%, which is the guard of #6165.
- **A second `or` arm on the left side to keep a model whose only series has one sample.** No measured day needs it (see Risks), and the item's criteria name the query of decision 1.

## Migration Plan

One release. The image of the runner and of the CronJob `openrouter-reconcile` carries the new query, and the next daily run uses it. The `[1d]` window and the evaluation time stay the same, so no stored data changes. A rollback is the revert of one constant.
