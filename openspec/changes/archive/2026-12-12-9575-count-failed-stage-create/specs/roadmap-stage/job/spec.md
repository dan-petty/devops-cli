# Spec Delta

## ADDED Requirements

### Requirement: A refused create of a stage Job writes a failed line

When the API refuses the create of a stage Job, the row `stage` SHALL write one result line with `job=stage`, `result=failed`, `class=refused_tool` and `infra=false`, and the unit name of the Job, and SHALL then raise the error as before.

#### Scenario: The API refuses the create with HTTP 403

- **WHEN** a round of the row `stage` submits a Ready item and the API refuses the create of its Job with HTTP 403
- **THEN** the round raises `ClusterJobError`, the check-out of the item is released, and exactly one line `job=stage result=failed class=refused_tool infra=false` with the unit name of the Job is logged
