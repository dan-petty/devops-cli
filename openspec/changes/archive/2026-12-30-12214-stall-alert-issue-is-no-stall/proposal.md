# Proposal: #12214

## Why
The incident step opens an issue for `RoadmapServiceItemStuck`. Refine records `refine.next_step` = `agent` on it, and an item with that step counts as stalled (#11685). So 24 hours later the issue counts itself, and the alert stays on after each other stalled item moves. The incident step closes the issue only after 24 hours with no alert, so nothing ends the loop.

## What Changes
- `src/devops_cli/roadmap/incident.py`: `incident_class` gives the class key of an issue that the incident step wrote.
- `src/devops_cli/roadmap/phase.py`: `is_stalled` returns false for the class `warning:RoadmapServiceItemStuck`.
- The description of the metric, the description of the alert and the documents state the rule.

The change fits one pull request.

## Capabilities

### Modified Capabilities
- `roadmap-phases`: the issue of the stall alert is not stalled. The issue of each other alert keeps its stall check.

## Impact
The metric, `devops roadmap inbox --kind stalled` and the alert count one item fewer while the issue of the alert is open. No setting changes.

## Feasibility
**Premise verdict:** holds.

- `is_stalled` in `src/devops_cli/roadmap/phase.py` reads no incident class, and its text says that an item with `refine.next_step` = `agent` is stalled.
- `close_quiet_alert_issues` in `src/devops_cli/roadmap/incident.py` closes an alert issue only when `ALERTS` holds no firing series of the alert in the last 24 hours.
- `incident.py` imports no module that imports `phase.py`, so the new import makes no cycle.

## Existing Tool Considered
None. The rule is a check of the roadmap Service on its own record.
