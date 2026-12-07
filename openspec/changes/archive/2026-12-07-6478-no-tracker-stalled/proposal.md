# Count no tracker as a stalled item

## Why

Closes #6478. `is_stalled` does not read `item.is_tracker`. A tracker with no claim, no running unit, no stop key and a phase age over `roadmap.stall.hours` counts as stalled, because `has_person_cause` ignores the refine and owner keys of a tracker (#7135). `get_item_age_metrics` adds it to `devops_cli_roadmap_stalled_items`, and the alert `RoadmapServiceItemStuck` fires for it. A tracker has no job of its own: its sub-issues deliver it. The requirement "Stalled alert omits tracker" of #6446 was not delivered.

## What Changes

- `is_stalled` returns false for a tracker. Each open sub-issue keeps its own check. A parent whose sub-issues are all closed is no tracker (#8226), so its check does not change.
- The description of `devops_cli_roadmap_stalled_items` says that a tracker is never stalled, and `docs/TELEMETRY.md` is regenerated.
- The capability `roadmap-phases` gains the requirement "Stalled alert omits tracker".

## Capabilities

- `roadmap-phases`: a tracker is never stalled.

## Impact

`RoadmapServiceItemStuck` no longer fires for a tracker. A sub-issue of a tracker still counts when it stalls.

## Feasibility

`is_stalled` (`src/devops_cli/roadmap/phase.py`) does not read `is_tracker` on `origin/main`, and the new tests fail there: an old tracker gives a stalled count of 1.

## Existing Tool Considered

None is necessary: the change adds one condition to the function that defines a stalled item. A filter in `get_item_age_metrics` only was rejected, because `is_stalled` holds the definition (AGENTS.md rule 11).
