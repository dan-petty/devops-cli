# Proposal

## Why

`RoadmapServiceItemStuck` fires all the time (#9202). Most of its series count Ready items that no Service row takes, so the alert hides the real stuck items. Since #7975 the stage and implement rows take only `type/bug` and `type/security` items, but `is_stalled` checks only the phase age, the running units, an owner claim and a person cause. Thus a Ready feature, docs or chore item stays stalled for all time. The alert is the third highest by alert-hours, and 8 of its 14 series are `phase="ready"`.

## What Changes

- Count each open Ready or Planned item that neither the stage filter nor the implement filter selects as **parked**, not stalled. Build both filters with the existing `parse_filters` and `StageFilter` from the settings `roadmap.stage.filter` and `roadmap.implement.filter`.
- Add `parked_count` to `ItemPhaseMetric` and send the gauge `devops_cli_roadmap_parked_items{repo, phase}`. No alert reads it.
- Declare the new gauge in `INSTRUMENTS`, and regenerate `docs/TELEMETRY.md`.
- Change the `RoadmapServiceItemStuck` rule from `sum by (repo, phase)` to `max by (repo, phase)`, so two pod series during a roll do not double the value.
- Change the rule summary to name the count of stalled items, because the oldest item of a phase can be a parked item. The description says that a parked item does not count.
- Append to the description of `devops_cli_roadmap_stalled_items` that a Ready or Planned item that neither row selects is parked and is not stalled. The old text says only that the phase age, the units, the cause and the claim decide, and it would be false after the change.
- Update the alerting rows of `docs/CLUSTER.md` and `k8s/README.md` for `RoadmapServiceItemStuck`: the summary names the count, and a parked item does not count.

The alert rule and the metrics row are observable behavior, so this change carries a spec delta. The change does not alter `is_stalled`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-metrics-dashboard`: the metrics row counts parked Ready and Planned items apart from stalled items and sends the parked gauge.
- `metric-instruments`: the new `devops_cli_roadmap_parked_items` gauge is declared in `INSTRUMENTS` and listed in the telemetry document.
- `roadmap-service-alerts`: `RoadmapServiceItemStuck` aggregates the stalled gauge with `max by (repo, phase)` and its summary names the count.

## Impact

- `src/devops_cli/github/metrics.py`: `ItemPhaseMetric`, `get_item_age_metrics`, `_emit_item_phases`.
- `src/devops_cli/telemetry/instruments.py`: `ROADMAP_PARKED_ITEMS`, and the description of `ROADMAP_STALLED_ITEMS`.
- `docs/TELEMETRY.md`: generated entry for the new gauge.
- `k8s/devops/monitoring/prometheus-rules-values.yaml`: the `RoadmapServiceItemStuck` rule.
- `docs/CLUSTER.md` and `k8s/README.md`: the alerting rows for `RoadmapServiceItemStuck`.
- `tests/github/test_github_metrics.py`, `tests/telemetry/test_telemetry_instruments.py`, `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`: the proof.

## Feasibility

Confirmed against the source of origin/main at the head `5a0ef0990`. `StageFilter` and `parse_filters` are at `src/devops_cli/roadmap/stage/stage.py:216-268`; the settings `roadmap.stage.filter` and `roadmap.implement.filter` are at `src/devops_cli/config/settings.py:1579-1585` and `1637-1643`; the cluster sets them to `type=bug` and `type=security` at `k8s/devops/configmap.yaml:215-218` and `308-312`; `is_stalled` at `src/devops_cli/roadmap/phase.py:283-315` reads no row filter; `ItemPhaseMetric` at `src/devops_cli/github/metrics.py:221-226` has no parked count; `_emit_item_phases` at `src/devops_cli/github/metrics.py:1256-1266` sends only the item and stalled gauges; and the rule at `k8s/devops/monitoring/prometheus-rules-values.yaml:457-464` uses `sum by` and names the oldest item number. The cluster measurements in the issue (about 1,790 alert-hours, 14 series and 8 Ready series) come from the issue data and are not re-run in this plan run; they are unverified here.

## Existing Tool Considered

The alternatives check of 2026-12-12 in the issue gives the verdict `none` and names no tool. No open, maintained tool computes the phase age of a roadmap item or checks which row filter selects an item. The change reuses the internal `parse_filters` and `StageFilter`, which the stage and implement rows use now. No new dependency. Internal code deleted: none. The change adds a field and a gauge and edits one rule, and it does not change `is_stalled`.

The change fits one pull request.
