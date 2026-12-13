# Design

## Context

The metrics row derives one phase for each open item and sends the item and stalled counts of each phase (`src/devops_cli/github/metrics.py:739-834`). `is_stalled` decides the stalled flag from the phase age, the running units, an owner claim and a person cause (`src/devops_cli/roadmap/phase.py:283-315`); it reads no row filter. The stage and implement rows select items with `StageFilter.matches` from `parse_filters` (`src/devops_cli/roadmap/stage/stage.py:216-268`), and the cluster sets both filters to bug and security items (`k8s/devops/configmap.yaml:215-218`, `308-312`). The alert sums the stalled gauge by `repo` and `phase` (`k8s/devops/monitoring/prometheus-rules-values.yaml:457-464`).

## Goals / Non-Goals

**Goals:**

- Mark a Ready or Planned item that no row can move as parked, and keep it out of the stalled count.
- Send a parked gauge so a person can see the parked work.
- Make the alert count each repository and phase once during a pod roll.
- Keep the summary useful when the oldest item of a phase is parked.

**Non-Goals:**

- Change `is_stalled`, the phase derivation, or the stall limit.
- Change the stage or implement selection, or add a row.
- Alert on parked items.
- Change the `judged` series of the refine judge, which the issue keeps out of this change.

## Decisions

### Build the row filters in `get_item_age_metrics`

`get_item_age_metrics` SHALL call `parse_filters((), load_settings().roadmap.stage.filter)` and `parse_filters((), load_settings().roadmap.implement.filter)` once per round, after it loads the settings for the stall limit. The metric and the rows then read one parser, so a change to a setting moves the metric with the rows.

### Park only Ready and Planned items

A parked item is an open Ready or Planned item where neither `StageFilter.matches` call is true. Other phases stay out: the stage and implement rows take only Ready and Planned items, so the question does not apply to them. A parked item adds 1 to `parked_count` of its phase and is not passed to `is_stalled`, so it adds 0 to `stalled_count`. A tracker stays no stalled item as before.

### Add `parked_count` and the parked gauge

`ItemPhaseMetric` gets `parked_count: int = 0` (`src/devops_cli/github/metrics.py:221-226`). `_emit_item_phases` sends `ROADMAP_PARKED_ITEMS` for each phase that holds items, and 0 once for a phase that emptied, beside the existing item and stalled sends (`src/devops_cli/github/metrics.py:1256-1266`). `ROADMAP_PARKED_ITEMS` is a gauge of unit `1` in `INSTRUMENTS` with the description of the parked item. The description of `ROADMAP_STALLED_ITEMS` says that a Ready or Planned item that neither row selects is parked and is not stalled, so the text stays true. `docs/TELEMETRY.md` is generated from the instruments.

### Aggregate the alert with `max by`

The two pods of a roll have the same gauge value for one repository and phase, so `max by (repo, phase)` gives the true count and `sum by` gives twice the count. The rule drops the oldest-item-number subquery from the summary and names `$value` as the count. The description keeps the runbook pointer and says that a parked item does not count. The summary text is `Count of stalled items of {{ $labels.repo }} in phase {{ $labels.phase }}: {{ printf "%.0f" $value }}`, which reads correctly for a count of 1.

## Rejected alternatives

- **Change only the alert and add no parked gauge.** The issue's acceptance needs a parked count, and a rule-only guard cannot tell from the metric which items a row can take (the issue's Existing Tool Considered). A person also loses the visibility into parked work.
- **Compute the row filters in the alert rule.** PromQL cannot read the settings `roadmap.stage.filter` and `roadmap.implement.filter`, which are code and cluster configuration (`k8s/devops/configmap.yaml:215-218`, `308-312`), and the series carry no item labels.
- **Pass the filters into `is_stalled`.** `is_stalled` is a pure predicate with other callers (`src/devops_cli/roadmap/phase.py:283`), and the issue says the change does not change it. Parking is about which row can move an item, not about the age of the item.
- **Keep `sum by` and divide by the pod count.** The pod count is not a label of the gauge, and a roll leaves a stale series for a time. `max by` is the simple standard and needs no extra series.

## Risks / Trade-offs

- **A setting and the cluster disagree** → The metric reads the loaded setting, which is the same setting that the rows read. A configuration test already refuses a bad filter entry.
- **A parked item is a real fault that no row takes** → The parked gauge makes it visible, and no alert reads it, so it does not hide a stuck item behind another alert.
- **A stale series after a roll** → `last_over_time(...[30m])` with `max by` reports the old and the new pod once, not their sum. The stale series ages out of the window.

## Migration Plan

The Service sends the new gauge with its next round after the deploy, and the alert rule reads only the existing stalled gauge. Deploy the Service and the rule together; no data migration and no rollback step beyond the previous manifests.

## Open Questions

None.
