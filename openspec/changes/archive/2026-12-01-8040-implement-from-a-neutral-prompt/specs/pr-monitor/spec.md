## MODIFIED Requirements

### Requirement: The wrapper sends nothing that draft readiness refuses
`mark_ready` SHALL judge the draft that its caller gives, or, when the caller gives none, the draft that `read_ready_draft` reads with the check runs of the head. When `draft_readiness` does not answer ready, it SHALL raise an error with the reason and SHALL send no `gh pr ready`. Only the `--force` of a person SHALL skip the decision.

#### Scenario: An implement draft with an unticked task group
- **WHEN** a caller gives an implement draft with a task that is not ticked
- **THEN** `mark_ready` raises an error that counts the unticked tasks and sends no `gh pr ready`

#### Scenario: A caller with no draft
- **WHEN** a caller gives no draft for a green implement pull request with a task that is not ticked
- **THEN** `mark_ready` reads the pull request, the check runs of its head and its change, raises an error that counts the unticked tasks, and sends no `gh pr ready`

#### Scenario: The force of a person
- **WHEN** a person passes `--force`
- **THEN** `mark_ready` sends `gh pr ready` with no decision
