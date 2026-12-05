## REMOVED Requirements

### Requirement: The job takes the highest priority first
**Reason**: The `implement.digest_clears` priority tiebreaker is removed with the `digest` clear rule (#8180).

## ADDED Requirements

### Requirement: The job takes the highest priority and lowest number first
A run SHALL take the items that the filter names with the highest priority first. Among equal priorities it SHALL take the lowest issue number first. An item with no priority SHALL go last.

#### Scenario: Priority order
- **WHEN** the roadmap holds a Staged Ready P3 item and a Staged Ready P0 item, both of low effort
- **THEN** the plan selects the P0 item first

#### Scenario: Same priority goes by lowest number
- **WHEN** two items of one priority are eligible
- **THEN** the plan selects the lower issue number first
