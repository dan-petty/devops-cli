# Design

## Context

See `proposal.md` - Why. `RoadmapResolveNoSuccess` is in group `roadmap-stewards` at `k8s/devops/monitoring/prometheus-rules-values.yaml:917-927`. Its expression at `:918-921` fires when `sum(increase(argo_workflows_workflowtemplate_triggered_total{name="roadmap-resolve"}[8h])) > 0` unless `sum(increase(argo_workflows_workflowtemplate_triggered_total{name="roadmap-resolve", phase="Succeeded"}[8h])) > 0`.

The controller starts a phase series at 1, and `increase()` does not count the first sample (`k8s/devops/monitoring/prometheus-rules-values.yaml:773-776`; `docs/TELEMETRY.md:72-82`, `:92-93`). `ArgoWorkflowFailed` at `:784-790` and `GitHubSettingsDriftFailed` at `:806-812` find a first sample with `series unless series offset 1h`. The existing fixture at `tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml:38-63` tests only counters that change after a sample at time 0. `promtool` 3.17.0 runs this fixture through `tests/prometheus/test_k8s_monitoring_alerting.py:775-806`.

## Goals / Non-Goals

**Goals:**

- Count a `roadmap-resolve` run or `Succeeded` series whose first sample in the 8-hour window is 1.
- Stay quiet with no run in the window, fire on failed runs, stay quiet on a first success, and fire on a first failed run.
- Test the first-sample cases with promtool and keep the rule valid for kubeconform.

**Non-Goals:**

- Change `RoadmapSplitNoSuccess` at `k8s/devops/monitoring/prometheus-rules-values.yaml:928-932`.
- Change the 8-hour window, severity, `for`, annotations, the controller metric, or the Alerting table row.
- Change any code under `src/`.

## Decisions

### D1: Add the `unless ... offset 8h` branch to both sides of the rule

Use this expression for `RoadmapResolveNoSuccess`:

```promql
(
  sum(increase(argo_workflows_workflowtemplate_triggered_total{name="roadmap-resolve"}[8h])) > 0
  or
  sum(
    argo_workflows_workflowtemplate_triggered_total{name="roadmap-resolve"}
    unless argo_workflows_workflowtemplate_triggered_total{name="roadmap-resolve"} offset 8h
  ) > 0
)
unless
(
  sum(increase(argo_workflows_workflowtemplate_triggered_total{name="roadmap-resolve", phase="Succeeded"}[8h])) > 0
  or
  sum(
    argo_workflows_workflowtemplate_triggered_total{name="roadmap-resolve", phase="Succeeded"}
    unless argo_workflows_workflowtemplate_triggered_total{name="roadmap-resolve", phase="Succeeded"} offset 8h
  ) > 0
)
```

The `series unless series offset 8h` branch is 1 only when the series does not exist 8 hours ago, which is a first sample in the window. It uses identical label sets on both sides, so `unless` matches each series. Comparison operators bind tighter than `or`, and `and`/`unless` bind tighter than `or`; each side is parenthesized before the outer `unless` so a first success cancels a run branch. This is the pattern of `ArgoWorkflowFailed` at `k8s/devops/monitoring/prometheus-rules-values.yaml:787-790`. The `increase()` branch stays so a series that existed 8 hours ago still fires when its count rises. A series that existed 8 hours ago and did not change in the window gives 0 on both branches, so a pause with no run stays quiet.

`promtool` 3.17.0 returned `SUCCESS` for this expression with four scratch cases at `interval: 4h` and `eval_time: 8h`: no run, `Failed` values `0 1 2`, `Failed` `0 1 2` plus `Succeeded` `_x2 1`, and `Failed` `_x2 1`.

### D2: Add the first-sample cases to the roadmap fixture

Add these cases to `tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` with `interval: 4h` and `eval_time: 8h`:

- No run in the window: no `roadmap-resolve` series, `exp_alerts: []`.
- First success in the window: `Failed` series `0 1 2` and `Succeeded` series `_x2 1`, `exp_alerts: []`. The `Failed` series keeps the run branch active, and the first `Succeeded` sample must cancel it.
- First failed run in the window: `Failed` series `_x2 1` and no `Succeeded` series, `exp_alerts` with the existing `severity: warning` label and annotations.

`_x2 1` gives no sample at time 0 and 4 hours and a first sample of 1 at 8 hours, as `_x20 1x40` does in `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:30-37`. Keep the existing cases `Two failed resolve runs with no success` and `One successful resolve run in the window`.

### D3: Keep the comment and other rules unchanged except for the first-sample note

Add a short comment above `RoadmapResolveNoSuccess` that names the first-sample branch and the `offset 8h` window. Leave the rule annotations, severity, `for`, the `RoadmapSplitNoSuccess` rule, and `k8s/README.md` unchanged.

## Rejected alternatives

- **Use `max_over_time` on the counters over 8 hours.** The metric is a scrape counter that keeps its accumulated value between runs (`k8s/devops/monitoring/prometheus-rules-values.yaml:773-776`; `docs/TELEMETRY.md:72-82`), so `max_over_time(series[8h]) > 0` stays true after one success and the alert never fires again for a later failure.
- **Keep the `increase()` expression only.** A scratch `promtool test rules` run with `promtool` 3.17.0 at `interval: 4h` and `eval_time: 8h` fired the alert for `Failed` `0 1 2` plus `Succeeded` `_x2 1`, and returned no alert for `Failed` `_x2 1`; the expression at `k8s/devops/monitoring/prometheus-rules-values.yaml:918-921` misses the first sample.
- **Fire on the absence of a success series.** That fires during a pause with no run and contradicts the rule description "ran in the last 8 hours" at `k8s/README.md:370` and the no-run case.
- **Lower the severity, remove the warning, or change the 8-hour window.** The first sample stays uncounted at `k8s/devops/monitoring/prometheus-rules-values.yaml:918-921`, so the false warning and missed first failure stay.

## Risks / Trade-offs

- The expression is longer and reads the same metric four times. The fixture keeps `eval_time: 8h` at `interval: 4h` (2 rounds), far under `MAX_PROMTOOL_ROUNDS` of 1,000 in `tests/prometheus/test_k8s_monitoring_alerting.py:261`, and the served-series check accepts the same metric name from `SERVED_SERIES`.
- A controller series that disappears and starts again within 8 hours counts as a new series at 1. This reflects a new controller series and matches the existing `ArgoWorkflowFailed` behavior.

## Open Questions

None.
