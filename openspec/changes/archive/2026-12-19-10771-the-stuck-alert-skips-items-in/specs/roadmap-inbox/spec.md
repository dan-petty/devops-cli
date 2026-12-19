## ADDED Requirements

### Requirement: The stalled list omits an item that waits behind a throttle
`devops roadmap inbox --kind stalled` SHALL use the stage and implement selection that `devops roadmap explain` reports, with the model clone of the repository, and SHALL list no item that waits only behind the stage or implement limit. It SHALL use the same check as `devops_cli_roadmap_stalled_items`.

#### Scenario: One stalled, one parked, one throttled and one fresh item
- **WHEN** the repository holds a Ready item that a stage rule leaves out for 48 hours and that the stage filter selects, a Ready item that no filter selects, a Ready item behind the stage run limit for 48 hours, and an item that changed phase one hour ago
- **THEN** `devops roadmap inbox --kind stalled` prints one line, for the rule-failed item

#### Scenario: Throttled item is omitted from the list
- **WHEN** the repository holds one old Ready item behind the stage run limit and one old Ready item that a stage rule leaves out
- **THEN** `devops roadmap inbox --kind stalled` prints one line for the rule-failed item, and its count equals the stalled count of `devops_cli_roadmap_stalled_items`
