# Spec Delta

## ADDED Requirements

### Requirement: A commit status that the App cannot read is no check
GitHub gives `null` in the rollup for a commit status, because the App has no permission for statuses. The `watch` row SHALL leave out such a node, as the REST read does, for a pull request of the roadmap and for each other open pull request.

#### Scenario: A commit status beside check runs
- **WHEN** the rollup of a pull request of Renovate and the rollup of a green plan draft each hold a passed check run and a `null` node
- **THEN** the round handles each pull request and marks the plan draft ready

#### Scenario: A commit status with no check run
- **WHEN** the rollup of a plan draft holds only a `null` node
- **THEN** the row reads the head as "no checks reported" and does not mark the draft ready
