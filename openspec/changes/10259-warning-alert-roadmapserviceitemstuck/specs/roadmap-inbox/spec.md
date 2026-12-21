## ADDED Requirements

### Requirement: The stalled list omits an item with an open dependency
`devops roadmap inbox --kind stalled` SHALL use the same open-dependency check as `devops_cli_roadmap_stalled_items` and SHALL list no item whose Dependencies section or quoted dependency title names an open issue.

#### Scenario: One stalled item and one item with an open dependency
- **WHEN** the repository holds one old Ready item with no open dependency and one old Ready item whose Dependencies section names an open issue
- **THEN** `devops roadmap inbox --kind stalled` prints one line, for the first item, and its count equals the stalled count of `devops_cli_roadmap_stalled_items`
