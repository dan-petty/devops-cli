## ADDED Requirements

### Requirement: The metrics row omits an item that waits behind a throttle
`get_item_age_metrics` SHALL not count an open item as stalled when its due stage or implement selection leaves it out only because the run limit or `roadmap.stage.planned_limit` holds. The metrics row SHALL pass the clone of the repository to that check. The metric SHALL still count an item that the due job leaves out because a rule fails or whose unit failed.

#### Scenario: Ready items behind and outside the stage limit
- **WHEN** the metrics row runs for a repository with one old Ready item behind the stage run limit and one old Ready item that the stage selection leaves out because a rule fails
- **THEN** the stalled count of `ready` is 1 and `devops_cli_roadmap_stalled_items` sends 1 for `ready`

#### Scenario: Planned item behind the implement limit
- **WHEN** the metrics row runs for a repository with one old Planned item behind the implement run limit
- **THEN** the stalled count of `planned` is 0 and `devops_cli_roadmap_stalled_items` sends 0 for `planned`
