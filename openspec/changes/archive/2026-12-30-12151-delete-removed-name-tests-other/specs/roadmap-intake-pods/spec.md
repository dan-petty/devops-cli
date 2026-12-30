# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Intake step runs batch and scoped triage without a clone or refine mark`
- TO: `### Requirement: Intake step runs batch and scoped triage without a clone`

## MODIFIED Requirements

### Requirement: Intake step runs batch and scoped triage without a clone
`devops roadmap step intake --repo <owner/name> [--item <n>]` SHALL run intake with no git clone and write one JSON result line. It SHALL exit 0 when it is done or has nothing to do, 75 when a transient error stops it, and 1 for another error. It SHALL pass `DEFAULT_ROADMAP_INTAKE_LIMIT` in batch mode. In scoped mode it SHALL write no last success and SHALL keep every other entry of the intake record.

#### Scenario: Batch P0 placement and scoped record preservation
- **WHEN** `run_intake_step` places a P0 fix in batch mode and then runs scoped mode for a second issue
- **THEN** batch mode passes `DEFAULT_ROADMAP_INTAKE_LIMIT`, `due_jobs` includes `Job.REFINE`, and scoped mode keeps the earlier entry of the record and writes no `schedule.json`

#### Scenario: Exit codes of the command
- **WHEN** `devops roadmap step intake` runs with a rate limit error, with another typed error, and with no valid repository
- **THEN** it exits 75, 1 and 1, and a normal run exits 0 with one result line
