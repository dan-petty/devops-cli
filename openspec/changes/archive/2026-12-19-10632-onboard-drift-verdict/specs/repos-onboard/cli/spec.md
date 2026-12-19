## ADDED Requirements

### Requirement: Drift of a plan is a verdict
The command `devops repos onboard` in plan mode SHALL exit 1 through `VerdictExit` when a row is pending, waiting, missing or invalid, so the command metrics record the status `verdict`. It SHALL exit 1 as a command error when a row is failed or not readable, and when a `--confirm` run has a finding.

#### Scenario: Pending row in a plan
- **WHEN** The test `test_a_plan_with_a_pending_row_records_the_status_verdict` in `tests/commands/test_repos_onboard.py` runs a plan on a repository with a changed merge setting
- **THEN** the exit code is 1 and the status is `verdict`

#### Scenario: Row that is not readable
- **WHEN** The test `test_a_plan_with_a_row_that_is_not_readable_records_the_status_error` in `tests/commands/test_repos_onboard.py` runs a plan with no `copier`
- **THEN** the exit code is 1 and the status is `error`
