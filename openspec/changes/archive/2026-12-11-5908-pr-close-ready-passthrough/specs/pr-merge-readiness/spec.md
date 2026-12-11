## MODIFIED Requirements

### Requirement: A pull request that cannot be read stops pr ready
`devops pr ready` SHALL stop with exit 1 and name the error when it cannot read the pull request.

#### Scenario: The read fails
- **WHEN** GitHub answers the read of the pull request with an error
- **THEN** `pr ready` exits 1, names the error, and does not mark the pull request ready

### Requirement: pr ready asks the readiness function
`devops pr ready` SHALL ask `draft_readiness` for the pull request, with the word of the author given, unless `--undo` is passed. It SHALL exit 1 for a refusal and give the count of the unticked tasks of an implement pull request, and SHALL exit 8 for a wait. A read of the item that fails SHALL stop the command with exit 1 and the error. `devops pr ready` SHALL pass undeclared `gh` arguments through and SHALL exit 2 with no `gh` call when given `-m`, `--monitor`, or `-f`.

#### Scenario: A partial implement pull request
- **WHEN** a person runs `devops pr ready` for a draft whose item holds `implement.pr` of it and whose `tasks.md` has an unticked task
- **THEN** the command exits 1, prints the count, and marks nothing

#### Scenario: The exit codes of the checks stay
- **WHEN** the draft has a running check, a failed check, or unread checks
- **THEN** the command exits 8, 1 and 1

#### Scenario: A branch with no item
- **WHEN** the head branch names no issue and the checks pass
- **THEN** the command marks the pull request ready as before

#### Scenario: The record cannot be read
- **WHEN** GitHub refuses the read of the item that the head branch names
- **THEN** the command exits 1 with the error and marks nothing

#### Scenario: Undo marks a pull request as draft without checking readiness
- **WHEN** a person runs `devops pr ready 42 --undo`
- **THEN** `pr ready` sends `gh pr ready 42 --undo` through `mark_draft` without calling `draft_readiness`
