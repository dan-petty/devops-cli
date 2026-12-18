# Proposal: #10590

## Why
The alert `RoadmapServiceItemStuck` tells the reader to run `devops roadmap inbox`, but the inbox lists no stalled item. The metric `devops_cli_roadmap_stalled_items` has the labels `repo` and `phase` only. An operator cannot name the items that the alert counts from any command (#10590).

## What Changes
- `devops roadmap inbox --kind stalled` lists each stalled item of a repository, with its number, its phase, its age and the reason that it is not parked. The list uses the same check as the metric (`is_stalled` in `src/devops_cli/roadmap/phase.py` and the parked check of `src/devops_cli/github/metrics.py`), so the list and the metric agree.
- The class `stalled` is new in `InboxKind`. It is a class that only `--kind stalled` reads, because it needs the label events of each open item and the running units of the cluster. The count of the gauge `devops_cli_roadmap_inbox_items` does not change.
- The description of the alert `RoadmapServiceItemStuck` names `devops roadmap inbox --kind stalled`. The row of the alert in `docs/CLUSTER.md` and `docs/roadmap/inbox.md` say the same.
- This is an observable command option, so the change carries a spec delta.

## Capabilities
- Modified capability: `roadmap-inbox` (one ADDED requirement).
- Modified capability: `roadmap-service-alerts` (one MODIFIED requirement: the description of the alert).

## Impact
Operators. No new command, no new setting and no new dependency. A run with `--kind stalled` reads the label events of each open item, as the metrics round does, and the Jobs of the cluster.

## Feasibility
Premise confirmed in source: `is_stalled` is at `src/devops_cli/roadmap/phase.py:283`. `get_item_age_metrics` in `src/devops_cli/github/metrics.py` counts an item as stalled when `_is_parked` is false and `is_stalled` is true. `devops roadmap inbox --help` shows no stalled class. `devops roadmap explain` takes one issue and so cannot list the set.

## Existing Tool Considered
`devops roadmap inbox` already has a class filter (`--kind`), so one class covers the need and no new command is built. No open tool lists the items of a project metric. Cost of the build: about 150 lines of code and tests, one session. The change deletes no code: it moves the stalled check of `get_item_age_metrics` into one function that the metric and the list both call.

This change fits one pull request.
