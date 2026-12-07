# Spec Delta

## ADDED Requirements

### Requirement: Stalled alert omits tracker
`is_stalled` SHALL return false for an open item whose `is_tracker` is true, so `devops_cli_roadmap_stalled_items` and `RoadmapServiceItemStuck` count no tracker. A parent whose sub-issues are all closed is no tracker and keeps its stall check.

#### Scenario: A tracker over the stall limit
- **WHEN** a tracker with the label `type/epic`, or with an open sub-issue, has a phase age over `roadmap.stall.hours`, no running unit and no claim, with or without a refine wait
- **THEN** `is_stalled` returns false

#### Scenario: A parent with only closed sub-issues
- **WHEN** a parent whose sub-issues are all closed has the same facts and no person cause
- **THEN** `is_stalled` returns true

#### Scenario: The gauge counts no tracker
- **WHEN** `get_item_age_metrics` reads one old open tracker and no other item
- **THEN** the stalled count of the phase of the tracker is 0
