## ADDED Requirements

### Requirement: The job leaves out an item that a stage Job checked out
The job SHALL leave out an item whose record holds `stage.job`, with a reason that names that Job. The round of the Service and the runner Job SHALL judge this with one rule.

#### Scenario: A stage Job revises the plan
- **WHEN** a Staged item records the check-out of a stage Job in `stage.job`
- **THEN** the plan selects nothing and leaves the item out with the reason that the stage Job works on it
