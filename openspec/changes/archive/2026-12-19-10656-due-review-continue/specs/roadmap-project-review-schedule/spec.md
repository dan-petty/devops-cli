## ADDED Requirements

### Requirement: A failed review does not stop the due run
The command `devops roadmap review due --run` SHALL run every selected week, and SHALL exit with the failures after the last week.

#### Scenario: A failed review does not stop the due run
- **WHEN** A week fails
- **THEN** one selected week fails
