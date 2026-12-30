# Spec Delta

## REMOVED Requirements

### Requirement: Settings, CLI result line, CronWorkflow, and job-success documentation
**Reason**: The requirement asks for a sentence of `docs/roadmap/job-success.md` and for the absence of an old rule in it. No program reads that page. The setting, the result line and the schedule are behavior and stay.
**Migration**: The requirement `Grade-check setting, result line and schedule` holds the setting, the result line, the schedule and the two runs on one day.

## ADDED Requirements

### Requirement: Grade-check setting, result line and schedule
`roadmap.grade_check.mode` (`RowMode`) SHALL default to `"plan"`, `devops roadmap step grade-check` SHALL log a `job=grade_check` result line, an Argo `CronWorkflow` SHALL run the step every 6 hours (`15 */6 * * *`) while each run builds one 7-day snapshot for each of 14 days so that a run counts a day once, and a run that finds no change SHALL write no comment and no issue update.

#### Scenario: Settings and CronWorkflow tests pass
- **WHEN** tests run `kube-linter` and `tests/roadmap/test_job_result.py`
- **THEN** all checks pass with `roadmap.grade_check.mode` validated as `RowMode`

#### Scenario: Two runs on one day
- **WHEN** the step runs at 05:15 and at 11:15 on one day with the same result lines
- **THEN** each run builds 14 snapshots 1 day apart, the held grade is the same, and the second run edits no issue
