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

### Requirement: A clean record lets the row judge the head again
The watch row SHALL read the review records of a green draft only. When a record holds the head, the row SHALL log each open lens, SHALL post no comment and SHALL NOT count the head as judged. After a later `clean` record of each open lens, the row SHALL judge the same head again.

#### Scenario: A record that appears between the read and the ready mark
- **WHEN** the first read of the round returns no record, and the read before the ready mark returns a `defects` record for the head
- **THEN** the row leaves the pull request a draft and posts no comment, and the round after a `clean` record of that lens marks the same head ready

#### Scenario: A record that only the ready path of a delivery reads
- **WHEN** the ready path of the step `fix-checks` reads a `defects` record that the row did not read, and the read of the next round fails
- **THEN** the round after a `clean` record of that lens marks the same head ready

#### Scenario: A ready pull request
- **WHEN** a green pull request of the Service is not a draft
- **THEN** the row sends no read of its comments
