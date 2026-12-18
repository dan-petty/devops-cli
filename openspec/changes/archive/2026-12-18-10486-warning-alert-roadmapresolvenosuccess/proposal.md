# Proposal: #10486

## Why

`RoadmapResolveNoSuccess` fires a warning when CronWorkflow `roadmap-resolve` ran in the last 8 hours and no run reached phase `Succeeded` (#10486). It gives a false warning after a first success and stays quiet after a first failed run.

Cause: The `increase()` branches of `RoadmapResolveNoSuccess` do not count the first sample of a phase series, which the Argo Workflows controller starts at 1 (`k8s/devops/monitoring/prometheus-rules-values.yaml:773-776`, `k8s/devops/monitoring/prometheus-rules-values.yaml:917-921`).

A failed run that increases the counter plus a first `Succeeded` series keeps the success branch at 0, so the alert fires although a run succeeded. A first `Failed` series with no earlier sample keeps the run branch at 0, so the alert stays quiet although a run ran and failed.

## What Changes

- Change the expression of `RoadmapResolveNoSuccess` in `k8s/devops/monitoring/prometheus-rules-values.yaml` to keep the `increase()` branches and add a first-sample branch with `or` on both the run side and the `Succeeded` side. Each side uses the pattern `sum(series unless series offset 8h) > 0` that `ArgoWorkflowFailed` and `GitHubSettingsDriftFailed` already use in the same file. Parenthesize each side before `unless`, so a first success cancels the alert.
- Keep the 8-hour window, the `severity: warning` label, `for: 0m`, the annotations, the comment's description of the controller metric, and the `RoadmapSplitNoSuccess` rule. The alert behavior changes, so this change carries a spec delta in `roadmap-pipeline-dashboard`.
- Add promtool cases to `tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` for a window with no run, a first success in the window, and a first failed run in the window. Keep the existing failed-runs and success-after-increase cases.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-pipeline-dashboard`: `RoadmapResolveNoSuccess` counts a run or `Succeeded` series whose first sample in the 8-hour window is 1, stays quiet when no run occurs, fires when a first failed run occurs, and the changed rule file passes kubeconform.

## Impact

- Changed files: `k8s/devops/monitoring/prometheus-rules-values.yaml` and `tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml`.
- Verification: `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs promtool over the rule and fixture, and `uv run pre-commit run kubeconform --hook-stage manual --all-files` validates the rendered manifests.
- No change to `src/`, `k8s/README.md`, the alert annotations, the `RoadmapSplitNoSuccess` rule, or a dependency.

## Feasibility

- `promtool` version 3.17.0 confirmed the premise in an offline `promtool test rules` run on 2026-12-17 at a 4-hour interval with `eval_time: 8h`. The current expression at `k8s/devops/monitoring/prometheus-rules-values.yaml:918-921` fired with `Failed` values `0 1 2` and `Succeeded` values `_x2 1` (`got: [0: Labels:{alertname="RoadmapResolveNoSuccess", severity="warning"}]` where no alert was expected). It returned `got: []` for `Failed` values `_x2 1` where an alert was expected.
- The same promtool run showed that the expression with `sum(... unless ... offset 8h) > 0` on both sides returned `SUCCESS` for no run, failed runs, a first success, and a first failed run.
- The rule comment at `k8s/devops/monitoring/prometheus-rules-values.yaml:773-776` states that the controller starts a series at 1 and that `increase()` does not count the first sample. `ArgoWorkflowFailed` at `k8s/devops/monitoring/prometheus-rules-values.yaml:784-790` uses the same `unless ... offset` branch, and `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:30-44` tests a first sample with `_x20 1x40`.
- The existing roadmap fixture at `tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml:38-63` tests only counters that change after an initial sample (`0 1 2` and `0 0 1`).
- **Premise verdict:** holds

## Existing Tool Considered

The alternatives check in #10486 records no tool. The change uses the existing `promtool` 3.17.0 check and PromQL in the project's rule file. No open tool covers a rule of this project. The change builds no parser or library; it edits one PromQL expression and its promtool fixture. Cost: about 3,000 tokens to build, about 500 tokens to keep and fix, and under 30 minutes elapsed. Internal code deleted: none.
