# Spec Delta

## REMOVED Requirements

### Requirement: The split row is a CronWorkflow only
**Reason**: One part of the requirement asks for issue numbers in `docs/roadmap/jobs.md`, which no program reads. One scenario asks only that the removed name `_run_split_adapter` stays absent. The one schedule is behavior and stays.
**Migration**: The requirement `The split row has one schedule` holds the schedule and the due table.

## ADDED Requirements

### Requirement: The split row has one schedule
The `split` row SHALL hold no place in `DEFAULT_DUE_TABLE` (`src/devops_cli/roadmap/run.py`), so CronWorkflow `roadmap-split` is its only schedule.

#### Scenario: The due table holds no split row
- **WHEN** A test reads `DEFAULT_DUE_TABLE`
- **THEN** `DEFAULT_DUE_TABLE` holds no row named `split`
