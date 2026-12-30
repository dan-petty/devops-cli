# Spec Delta

## REMOVED Requirements

### Requirement: Review environment has no conventions reader
**Reason**: It demanded the absence of names in a module. A reader with another name passes that check.
**Migration**: The requirement "The review environment finds the repository and checks a criterion command" keeps the behavior.

## ADDED Requirements

### Requirement: The review environment finds the repository and checks a criterion command
`reviewed_tree` SHALL give the root of the repository that holds a folder. `validate_criteria_command` SHALL accept a command of the read-only allowlist.

#### Scenario: A subfolder and a read-only command
- **WHEN** a test calls `reviewed_tree` for a subfolder of a repository, and `validate_criteria_command` for `git status`
- **THEN** the first call gives the root of the repository, and the second call accepts the command with no error
