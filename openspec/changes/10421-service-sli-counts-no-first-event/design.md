# Design

## Context

See `proposal.md` - Why.

- `_Queries._sum` (`src/devops_cli/grafana/service_dashboard.py:329-330`) builds `sum(<function>(<selector>[<window>]))`. `error_ratio` (`:337-345`) uses it for the requests and failed requests, `total_events` (`:359-363`) uses it for the low-sample guard, and `_fixed_rules` (`:683-691`) and `_burn_rate_alert_rules` (`:713-742`) read those queries.
- `_variable_rules` (`:694-705`) builds `sum by (<labels>) (increase(<metric>{<fixed>}[<window>]))` for each page window and the SLO window.
- The Errors chart calls `error_ratio(_STEP, "rate")` (`:857`) and `traffic` calls `_sum("rate", ...)` (`:394`). The annotation query (`:219`) holds its own `increase()` over `argocd_app_sync_total`. Custom `good_events` and `valid_events` go through `_with_window` (`:332-335`) only.
- `tests/fixtures/dashboard_queries/service-template.yaml` and `service-template-variables.yaml` hold the promtool cases of the template, and `tests/prometheus/test_dashboard_queries.py` checks that each case `expr` equals the panel target and runs `promtool test rules`.
- `promtool, version 3.17.0` is the Prometheus version of the cluster, and `first_over_time` is stable there (`openspec/changes/archive/2026-12-14-9548-reconcile-openrouter-misses-the-first-spend/design.md:99`).
- The archived change `openspec/changes/archive/2026-12-14-9548-reconcile-openrouter-misses-the-first-spend/design.md:83` and `:120` records that `last_over_time(<selector>[<window>] offset <window>)` is the absence check, and that an instant selector `<selector> offset <window>` looks at the 5-minute lookback and treats an old series with a gap as new.

## Goals / Non-Goals

**Goals:**

- Every template-built `increase()` total over the requests or failed-requests counter counts the first value of a series that starts in the window.
- A series that exists in the preceding window contributes its `increase()` only, and a zero-start series adds zero.
- A new series with one sample stays in the result, so the SLI does not drop it.
- Custom `good_events` and `valid_events` expressions stay as they are.

**Non-Goals:**

- A correction query in each service table or a change to the Argo Workflows metric source. The issue forbids the first, and the controller is outside this repository.
- `rate()` queries (Traffic and the Errors chart) and the Argo CD annotation query.
- Custom `good_events` and `valid_events` expressions, which the template substitutes and does not parse.
- The hand-written alert rules of `k8s/devops/monitoring/prometheus-rules-values.yaml`, and the service specs and generated dashboards in dan-petty/homelab.

## Decisions

### 1. Add the first value of a new series with `first_over_time`

Add this helper to `src/devops_cli/grafana/service_dashboard.py`:

```python
def _counter_increase(selector: str, window: str) -> str:
    increase = f"increase({selector}[{window}])"
    first = f"first_over_time({selector}[{window}])"
    new = f"{first} unless last_over_time({selector}[{window}] offset {window})"
    return f"({increase} + ({new})) or ({new}) or {increase} or {first} * 0"
```

`_Queries._sum` uses it when `function == "increase"` and keeps the plain form for `rate`:

```python
def _sum(self, function: str, selector: str, window: str) -> str:
    if function == "increase":
        return f"sum({_counter_increase(selector, window)})"
    return f"sum({function}({selector}[{window}]))"
```

`_variable_rules` builds its selector and wraps the same helper in its grouping:

```python
selector = f"{metric}{{{fixed}}}"
expr = f"sum by ({labels}) ({_counter_increase(selector, window)})"
```

Each arm has a job, and a `promtool test rules` probe on `m` at an interval of 1 minute with an evaluation at 6 minutes and a 2-minute window gives the per-series values below:

| Series | Values | Plain `increase` | Corrected |
| --- | --- | --- | --- |
| old flat | `5 5 5 5 5 5 5` | `0` | `0` |
| old rising | `0 1 2 3 4 5 6` | `2` | `2` |
| new one sample | `_ _ _ _ _ 1` | absent | `1` |
| new rising | `_ _ _ _ _ 1 3` | `3` | `4` |
| new zero start | `_ _ _ _ _ 0 2` | `2` | `2` |

- `increase + new` adds the first value of a new series to its deltas. A new series that starts at 1 adds 1; a series that starts at 0 adds 0.
- `or new` keeps a new series that has one sample, for which `increase` is absent.
- `or increase` keeps an old series, for which `new` is absent because `last_over_time(... offset ...)` finds it in the preceding window.
- `or first * 0` keeps an old series that has one sample in the window as zero, not as its full counter value.

The probe of the template queries gives:

- `sum(increase(argo_workflows_workflowtemplate_triggered_total{name="review-data", phase="Failed"}[28d]))` with one sample of `1` returns no sample; the corrected expression returns `{} 1E+00`.
- The fixture series `0 998` and `0 2` give `998` and `2` with the corrected expression, so the existing SLI `0.998`, budget left `0.8` and burn rate `0.2` keep their values.
- `promtool check rules` on a recording rule that holds the expression prints `SUCCESS: 1 rules found`.

The new-series absence check uses `last_over_time(<selector>[<window>] offset <window>)` and not `<selector> offset <window>`. The archived probe at `openspec/changes/archive/2026-12-14-9548-reconcile-openrouter-misses-the-first-spend/design.md:83` and `:120` shows that the instant selector misses a sample older than the 5-minute lookback and counts an old series with a gap as new.

### 2. Rejected alternatives

- **`present_over_time(<selector>[<window>]) unless <selector> offset <window>` with `or (increase(...) * 0)` from the proposed design of #10421.** Two probes reject it. A zero-start series `0 998` becomes `999` instead of `998`, because `present_over_time` adds 1 to every new series, and a new series with one sample of `1` returns no sample, because `increase` is absent on both sides of the addition and the `or increase * 0` arm is absent too. The `first_over_time` form of decision 1 gives `998` and `1`.
- **`min_over_time` in place of `first_over_time`.** A new series that resets inside the window has `min_over_time` 0, so its first value is lost (`openspec/changes/archive/2026-12-14-9548-reconcile-openrouter-misses-the-first-spend/design.md:103`). `first_over_time` is stable in Prometheus 3.17.0, so the template takes the exact first value.
- **`<selector> offset <window>` in place of `last_over_time(<selector>[<window>] offset <window>)`.** The archived probe gives `2.8805E+03` instead of `1.3805E+03` for a series with a gap before the window, because the 5-minute lookback treats it as new (`openspec/changes/archive/2026-12-14-9548-reconcile-openrouter-misses-the-first-spend/design.md:83`).
- **A correction query in each service table.** The issue forbids it, and the template owns every generated dashboard and recording rule.
- **A zero sample at the metric source.** The Argo Workflows controller is outside this repository, and `docs/TELEMETRY.md:76-77` records that the `/metrics` scrape gets no created-timestamp zero sample.
- **Rewriting custom `good_events` and `valid_events`.** The template cannot tell which part of an arbitrary PromQL expression is a counter selector, and a string rewrite can change its meaning. `_with_window` (`src/devops_cli/grafana/service_dashboard.py:332-335`) keeps its substitution-only role.

### 3. Which queries change

`_Queries.error_ratio` with the default `increase` changes the SLI, budget left, burn rate, fixed recording rules and burn-rate alert expressions. `total_events` changes the low-sample guard when `valid_events` is unset. `_variable_rules` changes the requests and failed-requests recording rules of a spec with `variables`. The `rate()` path of `_sum`, the Argo CD annotation query and custom `good_events` and `valid_events` do not change.

## Risks / Trade-offs

- **An old series with one sample in the window contributes 0.** The template cannot know the delta since the window start from one sample, and the `first * 0` arm keeps the series at 0 rather than adding its full counter value. → This case is rare for the SLO windows, and the alternative of adding the full value is worse.
- **The query repeats the selector five times and grows the dashboard JSON.** → Prometheus and Grafana accept the longer expression; no test limits query length. `tests/prometheus/test_dashboard_queries.py` evaluates the exact query with promtool.
- **`rate()` panels still drop a single-sample series.** → The issue names the `increase()` SLI and recording rules; the Traffic and Errors panels are instant views and are out of scope.
- **The homelab dashboards and rules regenerate outside this repository.** → The post-merge check runs the template and promtool tests, and the homelab table regenerates from the released template.

## Migration Plan

One release. When dan-petty/homelab regenerates its dashboards and rules with the new devops-cli, the template writes the corrected queries. No stored data or rule names change. A rollback is the revert of the template change.
