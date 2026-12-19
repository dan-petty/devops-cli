## ADDED Requirements

### Requirement: A command row that times out is not readable
A readiness row that runs a devops command SHALL get the state `not readable` when the command runs out of time. The project-review run SHALL go on.

#### Scenario: The child command runs out of time
- **WHEN** the command of a row raises a timeout
- **THEN** the fact of the row has the state `not readable`
- **AND** the run does not fail
