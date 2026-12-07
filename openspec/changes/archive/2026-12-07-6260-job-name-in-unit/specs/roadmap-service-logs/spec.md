# Spec Delta

## ADDED Requirements

### Requirement: The result line of a Job attempt names the Job in unit
The `roadmap job result` line of an attempt that a Job pod ran SHALL hold `unit=<Job name>` for the implement, fix-checks, fix-conflict and stage jobs, also when the Service writes the line for a Job that left none. The line of a job that runs only in the Service process SHALL hold `unit=-`.

#### Scenario: An implement, fix-checks or fix-conflict Job is reported
- **WHEN** `uv run pytest tests/roadmap/implement/test_roadmap_implement_submit.py tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_fix_conflict.py` runs the report of an ended Job
- **THEN** the result line holds `unit=` with the name of the Job

#### Scenario: A stage Job ends
- **WHEN** a stage Job logs the lines of its attempt, ends on its deadline, or fails with no check-in that the Service reads
- **THEN** each line holds `unit=` with the name of the stage Job

#### Scenario: A Service-only job
- **WHEN** refine writes a result line
- **THEN** the line holds `unit=-`
