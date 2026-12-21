## ADDED Requirements

### Requirement: Template renders of one process run one at a time
`devops repos onboard` and the Service `onboard` job SHALL NOT run two Copier renders of one process at the same time, so that no two renders refresh the shared mirror together.

#### Scenario: Two lanes render at once
- **WHEN** two threads of one process start a render
- **THEN** the second Copier run starts after the first one ends
