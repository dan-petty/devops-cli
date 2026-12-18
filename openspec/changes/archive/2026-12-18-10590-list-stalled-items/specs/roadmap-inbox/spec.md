## ADDED Requirements

### Requirement: The inbox lists each stalled item that the alert counts
`devops roadmap inbox --kind stalled` SHALL list each open item that the metric `devops_cli_roadmap_stalled_items` counts, with the same check as the metric, and no other item. Each line SHALL show the number, the age, the phase and the filter that selects the item, and SHALL name `devops roadmap explain <number>`. A run without `--kind stalled` SHALL list no line of this class.

#### Scenario: One stalled, one parked and one fresh item
- **WHEN** the repository holds a Ready item that no job takes for 48 hours and that the stage filter selects, a Ready item that no filter selects, and an item that changed phase one hour ago
- **THEN** `devops roadmap inbox --kind stalled` prints one line, for the first item

#### Scenario: No stalled item
- **WHEN** no open item is stalled
- **THEN** the output holds no section of the class `stalled`
