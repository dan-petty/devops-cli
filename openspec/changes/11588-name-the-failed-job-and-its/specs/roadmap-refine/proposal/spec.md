## ADDED Requirements

### Requirement: The refine input holds the failed job lines of an incident
The refine proposal request of an incident SHALL hold the `body` of the issue, with each failed job name, failed step and error line of the incident.

#### Scenario: Refine input built from an incident body
- **WHEN** a test builds the refine proposal request from the body of the incident that the test filed on the GitHub API fake
- **THEN** the request body holds the failed job name, its failed step and the error lines
