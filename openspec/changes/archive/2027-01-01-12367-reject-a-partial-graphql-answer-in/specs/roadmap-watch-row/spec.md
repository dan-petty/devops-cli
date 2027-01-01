# Spec Delta

## ADDED Requirements

### Requirement: A GraphQL error that is not about a commit status uses the REST read
The `watch` row SHALL take the REST read of the open pull requests in the same round, and SHALL write one warning that names the error, when the answer to the open pull request query holds an error that is not the missing permission for a commit status. The row SHALL raise no `AttributeError` for such an answer.

#### Scenario: Partial answer with a resource-limit error
- **WHEN** the GraphQL fake answers one plan draft whose rollup holds a passed check run and a `null` check entry, with the error `RESOURCE_LIMITS_EXCEEDED`, and the REST fake answers the same draft
- **THEN** the round logs one warning that names `RESOURCE_LIMITS_EXCEEDED`, sends the REST read of the pull request, and marks the draft ready from the REST answer

### Requirement: The missing permission for a commit status keeps the GraphQL read
The `watch` row SHALL keep the answer valid and SHALL NOT take the REST read of the open pull requests when every error of the answer is the missing permission for a commit status: an error whose type is `FORBIDDEN` and whose path passes through `statusCheckRollup` of a commit node of the open pull request query.

#### Scenario: Only the commit-status permission error
- **WHEN** the GraphQL fake answers a green plan draft and one error with the type `FORBIDDEN` and a path through `statusCheckRollup`
- **THEN** the round marks the draft ready from the GraphQL node, reads no check runs with REST, and writes no warning that names the REST read

### Requirement: A GraphQL answer with null data uses the REST read
The `watch` row SHALL take the REST read of the open pull requests in the same round, and SHALL raise no `AttributeError`, when the answer to the open pull request query holds `data: null`.

#### Scenario: Answer with null data
- **WHEN** the GraphQL fake answers `data: null` and the REST fake answers an open plan draft
- **THEN** the round completes, sends the REST read of the pull request, and marks the draft ready from the REST answer
