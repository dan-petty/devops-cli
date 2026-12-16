# Proposal: warning alert RoadmapServiceItemStuck (#10047)

## Why

The warning alert `RoadmapServiceItemStuck` fired for dan-petty/homelab with 3 planned items. Its description says that a parked item does not count: an item that the stage row and the implement row do not take. The alert rule reads `devops_cli_roadmap_stalled_items`, and the Service already leaves the items that the two row filters reject out of that gauge (#9202). It does not apply the effort set of the implement row (`roadmap.implement.effort`: `low` and `medium`). So a Planned `type/bug` or `type/security` item of high effort, or with no effort label, counts as stalled although neither row takes it, and the alert fires for it.

## What Changes

- Fix the parked predicate of the metrics row: the implement row filter that the parked check uses includes the effort set of `roadmap.implement.effort`. Of the 2 effort values of the set, both (`low`, `medium`) are taken by the implement row; an item of `high` effort or with no effort label is parked when the stage filter does not select it.
- Update the descriptions of `devops_cli_roadmap_stalled_items` and `devops_cli_roadmap_parked_items` in `src/devops_cli/telemetry/instruments.py` and regenerate `docs/TELEMETRY.md`.
- Add the `RoadmapServiceItemStuck` fixture cases that the issue names to `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`: three parked planned items (stalled 0, parked 3) stay quiet, and one eligible stalled planned item fires with a count of 1.
- Add tests in `tests/github/test_github_metrics.py` for a Planned bug of high effort, of no effort and of low effort.
- Correct the `RoadmapServiceItemStuck` row of the Alerting table in `docs/CLUSTER.md` to name a stall of one phase of 24 hours and the parked item.

The Service's parked count and stalled count are observable through `devops_cli_roadmap_parked_items` and `devops_cli_roadmap_stalled_items`, so the change carries a spec delta. The alert rule expression, its annotations and its manifest do not change: the rule has no predicate over items.

## Capabilities

### New Capabilities

### Modified Capabilities

- `project-metrics-dashboard`: the parked requirement names the implement row's effort set as part of the filter that selects an item.
- `roadmap-service-alerts`: the stuck-item requirement gains the scenario of three parked planned items that stays quiet.

## Impact

- `src/devops_cli/github/metrics.py` (`get_item_age_metrics`, `_is_parked`).
- `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`, `docs/CLUSTER.md`.
- `tests/github/test_github_metrics.py`, `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`.
- No manifest, dependency, API or message change.

Fits one pull request.

## Feasibility

Confirmed against the source and a probe at devops-cli 0.370.5 (commit 6dad946a3).

- The alert rule reads `devops_cli_roadmap_stalled_items` through `max by (repo, phase)` (`k8s/devops/monitoring/prometheus-rules-values.yaml:477-486`). It has no predicate over items. The "Fix the alert rule predicate" choice of the Proposed design cannot be made at the rule.
- The metrics row derives the gauge in `get_item_age_metrics` (`src/devops_cli/github/metrics.py:801-905`). `_is_parked` (`src/devops_cli/github/metrics.py:769-776`) already counts a Ready or Planned item as parked and not stalled when neither row filter selects it (#9202). The Proposed design statement that the rule counts planned items that neither row takes is not true of this tree.
- The implement row runs one pass for each value of `roadmap.implement.effort` (`src/devops_cli/config/defaults.py:1114`, `k8s/devops/configmap.yaml:340-344`) through `effort_filter` (`src/devops_cli/roadmap/implement/implement.py:145-156`), and `docs/roadmap/implement.md:28` says that an item of high effort stays out of the default set. `_is_parked` does not apply that set. A probe with the homelab filters (`type=bug,type=security`) and `roadmap.implement.effort=low,medium` on a Planned `type/bug` item 30 hours old printed:
  - `()`: implement row takes False, `ItemPhaseMetric(phase='planned', count=1, stalled_count=1, parked_count=0)`
  - `('effort/high',)`: implement row takes False, `ItemPhaseMetric(phase='planned', count=1, stalled_count=1, parked_count=0)`
  - `('effort/low',)`: implement row takes True, `ItemPhaseMetric(phase='planned', count=1, stalled_count=1, parked_count=0)`
- The issue timeline has the first k8s update of devops-cli to a release with #9202 (v0.356.0, which includes v0.343.0) at 2026-12-14T20:27Z, after the alert began. An alert from a parked `type/feature` item resolves on that deploy. The remaining effort gap is the part this change fixes, and the fixture cases guard both behaviors.

The re-scope is the parked predicate of the metrics row plus the fixture cases that the issue names. No alert rule expression change and no compensating code is made.

## Existing Tool Considered

The alternatives check in #10047 gives verdict `none` and found no tool. The need is the parked predicate of the existing parked count of the Service and the existing `promtool` rule tests. No open, maintained tool replaces them. The change extends the existing code and the existing fixture, adds no dependency and deletes no internal code.
