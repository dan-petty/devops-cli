## MODIFIED Requirements

### Requirement: Settings, CLI result line, CronWorkflow, and job-success documentation
`roadmap.grade_check.mode` (`RowMode`) SHALL default to `"plan"`, `devops roadmap step grade-check` SHALL log a `job=grade_check` result line, an Argo `CronWorkflow` SHALL run the step every 6 hours (`15 */6 * * *`) while each run builds one 7-day snapshot for each of 14 days so that a run counts a day once, a run that finds no change SHALL write no comment and no issue update, and `docs/roadmap/job-success.md` SHALL document the held-grade rule instead of the 80% rule.

#### Scenario: Settings, CronWorkflow, and docs tests pass
- **WHEN** tests run `pytest tests/docs/test_docs.py`, `kube-linter`, and `tests/roadmap/test_job_result.py`
- **THEN** all checks pass with `roadmap.grade_check.mode` validated as `RowMode` and `docs/roadmap/job-success.md` stating the held-grade rule

#### Scenario: Two runs on one day
- **WHEN** the step runs at 05:15 and at 11:15 on one day with the same result lines
- **THEN** each run builds 14 snapshots 1 day apart, the held grade is the same, and the second run edits no issue
