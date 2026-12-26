## MODIFIED Requirements

### Requirement: The split row is a CronWorkflow only
The `split` row SHALL hold no place in `DEFAULT_DUE_TABLE` (`src/devops_cli/roadmap/run.py`), so CronWorkflow `roadmap-split` is its only schedule, and `docs/roadmap/jobs.md` SHALL name `#4819` for `split` and remove the `#4812` `group` row.

#### Scenario: The due table holds no split row
- **WHEN** A test reads `DEFAULT_DUE_TABLE`
- **THEN** `DEFAULT_DUE_TABLE` holds no row named `split`

#### Scenario: The split adapter leaves the row table
- **WHEN** `git grep -n '_run_split_adapter' -- src/` runs
- **THEN** it prints no line and exits 1
