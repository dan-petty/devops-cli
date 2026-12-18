# Proposal

## Why

The service dashboard template of devops-cli builds its SLI, error budget, burn rate, recording rules and low-sample guard from `increase()` over counters (`src/devops_cli/grafana/service_dashboard.py:337-345`, `:359-363`, `:703`). A counter series that starts at its first event, such as `argo_workflows_workflowtemplate_triggered_total` of the Argo Workflows controller, has 1 as its first sample, so `increase()` gives 0 or no sample for that event and the first run of a rare job burns no error budget (#10421). This change removes the cause in the template for every generated dashboard and recording rule.

## What Changes

- Add a first-event term to every template-built `increase()` total over a counter selector. The term adds `first_over_time` of a series that is present in the window and absent from the preceding window, keeps the plain increase for an old series, adds zero for a series that starts at zero, and keeps a new series that has only one sample.
- Apply it to the SLI, budget and burn-rate queries, to the fixed recording rules through `_Queries.error_ratio`, to the low-sample guard through `total_events`, and to the variable recording rules in `_variable_rules`.
- Leave the `rate()` queries (Traffic and Errors), the Argo CD annotation query, and custom `good_events` and `valid_events` expressions unchanged.
- Update the query expectations in `tests/fixtures/dashboard_queries/service-template.yaml` and `service-template-variables.yaml`, add promtool cases where a new series starts at its first sample, and add unit tests in `tests/grafana/test_service_dashboard.py`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `service-dashboard-template`: add requirements that template counter totals count the first event of a new series in the SLI, the recording rules and the low-sample guard, and that custom event expressions stay unchanged.

## Impact

- `src/devops_cli/grafana/service_dashboard.py`: add one expression helper and use it in `_Queries._sum` and `_variable_rules`.
- `tests/grafana/test_service_dashboard.py`, `tests/fixtures/dashboard_queries/service-template.yaml` and `tests/fixtures/dashboard_queries/service-template-variables.yaml`.
- No new dependency, no manifest change and no generated document change. The service specs in dan-petty/homelab regenerate their dashboards and rules from the template after release.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds

- The code has the defect: `src/devops_cli/grafana/service_dashboard.py:337-345` builds the SLI from `sum(increase(...))`, `:359-363` builds `total_events` the same way, and `:703` builds each variable rule with `increase()`. The module has no `first_over_time` or `present_over_time`.
- `promtool, version 3.17.0` reproduces the defect and the fix. For a series of `argo_workflows_workflowtemplate_triggered_total{name="review-data", phase="Failed"}` with one sample of `1`, `sum(increase(...[28d]))` returns no sample, and the corrected expression returns `{} 1E+00`. For the zero-start series `0 998`, the corrected expression returns `998`, so the fixture values `0.998`, `0.8` and `0.2` stay unchanged.
- `promtool check rules` accepts the corrected expression (`SUCCESS: 1 rules found`).
- `first_over_time` is stable in Prometheus 3.17.0: `openspec/changes/archive/2026-12-14-9548-reconcile-openrouter-misses-the-first-spend/design.md:99` records that `promtool test rules` evaluates it with no experimental flag, and the probe of this plan confirms it.
- Not confirmed: the live homelab `devops-devops-jobs` table and its Prometheus query. The table is in another repository and the template regenerates its output there; the offline promtool probe reproduces the same series shape.

## Existing Tool Considered

The alternatives check in #10421 records verdict `none`. Prometheus PromQL covers the need and the template already uses it, so the change adds no library and needs no metric-source change. It deletes no internal code: it adds one expression helper in `src/devops_cli/grafana/service_dashboard.py` and changes its call sites. The cost to build, keep and fix it is about 2,000 tokens and 1 hour.
