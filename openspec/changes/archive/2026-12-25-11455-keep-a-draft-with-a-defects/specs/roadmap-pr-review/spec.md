# Spec Delta

## ADDED Requirements

### Requirement: The review step holds a draft with a defects record
The review step SHALL mark a draft pull request ready only when its current head has no open `defects` review record.

#### Scenario: Review step of a draft with a defects record
- **WHEN** a test on the GitHub API fake runs the review step for a draft pull request whose current head has a `defects` review record and whose verdict is mergeable
- **THEN** the review step leaves the pull request a draft and runs no `gh pr ready`
