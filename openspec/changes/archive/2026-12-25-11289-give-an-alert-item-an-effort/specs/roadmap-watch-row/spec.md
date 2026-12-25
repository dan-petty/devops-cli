# Spec Delta

## MODIFIED Requirements

### Requirement: Staged effort items keep one path via due_jobs
`watch` SHALL query `due_jobs` for Staged plan drafts and SHALL send no ready request when `due_jobs` names `implement` for that item head (`#5505`). For a Staged bug item with no effort, `watch` SHALL use the effort that the next implement round writes from the size of the plan.

#### Scenario: Effort item stays draft
- **WHEN** `due_jobs` names `implement` for a Staged item head with passing checks
- **THEN** `watch_round` sends 0 ready requests and leaves `stage.ready` unset

#### Scenario: A green plan of a bug item with no effort
- **WHEN** the checks of the plan draft of a Staged bug item pass before an implement round gives the item an effort, and the plan has 4 tasks
- **THEN** `watch_round` sends 0 ready requests

#### Scenario: A green plan with more than 20 tasks and no effort
- **WHEN** the same plan has 25 tasks
- **THEN** `watch_round` marks the plan draft ready for G1
