## ADDED Requirements

### Requirement: The metrics row omits an item with an open dependency
`get_item_age_metrics` SHALL not count an open item as stalled when its Dependencies section or quoted dependency title names an open issue, by the same rule as `is_stalled`. `devops_cli_roadmap_stalled_items` SHALL equal the count of items for which `is_stalled` returns true.

#### Scenario: A stalled item and an item with an open dependency
- **WHEN** the metrics row reads one old open item with no open dependency and one old open item whose Dependencies section names an open issue
- **THEN** the stalled count of the phase is 1 and `devops_cli_roadmap_stalled_items` sends 1 for that phase

### Requirement: The stalled gauge holds its last value when a round reads no phase metrics
When the metrics row reads no item phase metrics for a repository, it SHALL send no `devops_cli_roadmap_stalled_items` sample and SHALL keep the value of the last successful round. It SHALL send 0 for a phase only when a successful read finds that the phase has no open item.

#### Scenario: A failed item-age read after a successful round
- **WHEN** one metrics round sends a stalled count of 1 for phase `ready`, the next round cannot read the label events or selection of the repository, and the following round succeeds again
- **THEN** the second round sends no stalled sample for `ready`, and the gauge keeps the value 1 until the third round sends its count

#### Scenario: A phase empties on a successful read
- **WHEN** a successful round reads an open item in phase `ready` and the next successful round reads no open item in that phase
- **THEN** the second round sends `devops_cli_roadmap_stalled_items` 0 for `ready` once
