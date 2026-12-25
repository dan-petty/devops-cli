# Spec Delta

## ADDED Requirements

### Requirement: A defects record holds the ready step
The watch row SHALL NOT return `DueStep.READY` for a green pull request whose current head has an open `defects` review record.

#### Scenario: Green draft with a defects record
- **WHEN** a test on the GitHub API fake reads a `defects` review record for the head of a green bot draft with the label `verdict/mergeable` and calls `due_steps` on its state
- **THEN** `due_steps` returns no `DueStep.READY` for the pull request

#### Scenario: Green draft with no review record
- **WHEN** a test on the GitHub API fake reads no review record for the head of a green bot draft with the label `verdict/mergeable` and calls `due_steps`
- **THEN** `due_steps` returns `DueStep.READY`
