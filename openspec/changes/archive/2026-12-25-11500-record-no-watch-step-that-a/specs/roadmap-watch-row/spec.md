# Spec Delta

## ADDED Requirements

### Requirement: A stopped watch round records no step that it did not make
When `AttemptKilled` stops the row `watch` during a step of a pull request, the row SHALL restore
the ledger entry of that pull request to the value it had before the round updated it, or remove
the entry when there was none, and SHALL propagate `AttemptKilled`. The ledger SHALL keep no step
mark or failed-head backoff from the interrupted round, so the next round makes the step.

#### Scenario: SIGTERM during the change to a draft
- **WHEN** a test runs `watch_round` with a fake GitHub, a ready bot pull request has a failed
  check, and `AttemptKilled` is raised in `mark_draft` for that pull request
- **THEN** `AttemptKilled` propagates, the ledger holds the entry from before the round, and the
  next round calls `mark_draft` again and changes the pull request to a draft

#### Scenario: SIGTERM during the pre-merge hold comment
- **WHEN** a test runs `watch_round` with a fake GitHub, an open delivery pull request has an
  unfinished step before the merge, and `AttemptKilled` is raised when the row writes the hold
  comment
- **THEN** `AttemptKilled` propagates, the ledger holds the entry from before the round, and the
  next round reads the gate and writes the hold comment

### Requirement: A DevOpsCLIError of a watch step rolls back the ledger entry
When a step of a pull request raises `DevOpsCLIError`, the row `watch` SHALL restore the ledger
entry of that pull request to the value it had before the round updated it, or remove the entry
when there was none, and SHALL propagate the error.

#### Scenario: A due step raises DevOpsCLIError
- **WHEN** a test runs `watch_round` with a fake GitHub and `DevOpsCLIError` is raised in
  `_apply_due_steps` for that pull request
- **THEN** `DevOpsCLIError` propagates and the ledger holds the entry from before the round
