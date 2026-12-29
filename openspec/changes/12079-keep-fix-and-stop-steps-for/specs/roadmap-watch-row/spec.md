# Spec Delta

## MODIFIED Requirements

### Requirement: A defects record holds the ready step
The watch row SHALL apply the open `defects` review record hold only to the READY path of `due_steps`. It SHALL NOT return `DueStep.READY` for a green draft whose current head has an open `defects` review record, and SHALL keep `DueStep.FIX_CHECKS` and `DueStep.STOP` due when the reviews ask for a fix or a stop and no other hold applies.

#### Scenario: Green draft with a defects record
- **WHEN** a test on the GitHub API fake reads a `defects` review record for the head of a green bot draft with the label `verdict/mergeable` and calls `due_steps` on its state
- **THEN** `due_steps` returns no `DueStep.READY` for the pull request

#### Scenario: Green draft with no review record
- **WHEN** a test on the GitHub API fake reads no review record for the head of a green bot draft with the label `verdict/mergeable` and calls `due_steps`
- **THEN** `due_steps` returns `DueStep.READY`

#### Scenario: Green draft with a FIX review and a current-head defects record
- **WHEN** a test calls `due_steps` on a green bot draft with `review=ReviewNext.FIX`, a `defects` review record for the current head, and no stop or claim
- **THEN** `due_steps` returns `(DueStep.FIX_CHECKS,)`

#### Scenario: Green draft with a STOP review and a current-head defects record
- **WHEN** a test calls `due_steps` on a green bot draft with `review=ReviewNext.STOP`, a `defects` review record for the current head, and no stop or claim
- **THEN** `due_steps` returns `(DueStep.STOP,)`

#### Scenario: Green draft ready for the mark with a current-head defects record
- **WHEN** a test calls `due_steps` on a green bot draft with `review=ReviewNext.READY` and a `defects` review record for the current head
- **THEN** `DueStep.READY` is absent from the returned steps
