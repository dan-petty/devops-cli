## ADDED Requirements

### Requirement: The brain read tools join the job role tables
The registry SHALL name `brain_search` and `brain_show` as read-only tools of the planning, implementation and review tables.

#### Scenario: Each job table holds the brain read tools
- **WHEN** A test asks the tool names of the planning, implementation and review holders.
- **THEN** Each table holds `brain_search` and `brain_show`, and the registry marks both read-only.
