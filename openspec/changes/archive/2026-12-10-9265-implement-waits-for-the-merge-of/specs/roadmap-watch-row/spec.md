## ADDED Requirements

### Requirement: The watch row sends a plan that names a workflow file to G1
When `due_jobs` names `implement` for a Staged item head, the watch row SHALL read the `tasks.md` of the plan at the head of the plan pull request and SHALL give `plan_names_workflow` to `due_jobs`. When the plan names a workflow file, the row SHALL mark the green plan draft ready for G1. The row SHALL read no `tasks.md` for a plan that `due_jobs` does not send to `implement`.

#### Scenario: An effort item whose plan names a workflow file
- **WHEN** a Staged item inside the effort pass has a green bot plan draft whose `tasks.md` at its head names `.github/workflows/example.yml`
- **THEN** `watch_round` marks the plan draft ready and records `stage.ready`

#### Scenario: An effort item whose plan names no workflow file
- **WHEN** the `tasks.md` at the head names no workflow file
- **THEN** `watch_round` sends 0 ready requests and leaves `stage.ready` unset

### Requirement: The watch row leaves a plan that it cannot read to implement
When GitHub gives no answer to the read of the plan at the head, the watch row SHALL log a WARNING, leave the plan draft to `implement` for that round, and go on with the next pull request of the round. `implement` reads the plan again and holds an item whose plan is not merged and names a workflow file.

#### Scenario: A plan that GitHub cannot read
- **WHEN** GitHub answers the read of the change folders at the head of a green effort plan draft with HTTP 502, and a second plan draft follows in the same read
- **THEN** `watch_round` raises no error, sends no ready request for the first plan draft, marks the second plan draft ready and runs `run_fix_checks_round`
