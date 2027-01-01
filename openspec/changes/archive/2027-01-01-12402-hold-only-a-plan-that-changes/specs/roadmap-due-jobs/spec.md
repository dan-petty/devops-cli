# Spec Delta

## MODIFIED Requirements

### Requirement: A Staged plan that names a workflow file takes the G1 path
`DueSubject` SHALL hold the fact `plan_names_workflow`. When it is true, `due_jobs` SHALL give a Staged item the G1 path whatever `effort_passes` says: it SHALL name no `implement` and SHALL keep the ready and fix steps of the watch. The fact SHALL be the result of `workflow_paths` over the `tasks.md` that the watch row reads.

#### Scenario: An effort item whose plan names a workflow file
- **WHEN** `due_jobs` evaluates a Staged item with `effort_passes=True`, `plan_names_workflow=True` and a green plan draft
- **THEN** the result holds `ready` and not `implement`

#### Scenario: An effort item whose plan names no workflow file
- **WHEN** `due_jobs` evaluates the same item with `plan_names_workflow=False`
- **THEN** the result holds `implement` and not `ready`
