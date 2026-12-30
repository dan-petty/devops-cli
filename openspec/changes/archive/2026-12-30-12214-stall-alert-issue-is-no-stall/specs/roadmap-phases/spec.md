## ADDED Requirements

### Requirement: The issue of the stall alert is not stalled
`is_stalled` SHALL return false for an issue that the incident step wrote with the class `warning:RoadmapServiceItemStuck`, so the issue of the alert does not keep its own alert on. The issue of each other alert SHALL keep its stall check. The metric, `devops roadmap inbox --kind stalled` and `RoadmapServiceItemStuck` use this check.

#### Scenario: The issue of the stall alert
- **WHEN** an open issue of the incident step has the class `warning:RoadmapServiceItemStuck`, `refine.next_step` = `agent` and a phase age over `roadmap.stall.hours`
- **THEN** `is_stalled` returns false, and `stalled_items` and the stalled count of `get_item_age_metrics` leave the issue out

#### Scenario: The issue of another alert
- **WHEN** the class is `warning:ArgoWorkflowFailed` and the other facts are the same
- **THEN** `is_stalled` returns true, and `stalled_items` and the stalled count hold the issue

#### Scenario: An issue that quotes the class
- **WHEN** the text of a person holds the marker of the class and does not start with the heading of the incident step
- **THEN** `is_stalled` measures the phase age, as for each other item
