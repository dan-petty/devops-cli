# Spec Delta

## MODIFIED Requirements

### Requirement: One issue for each CI job-time key
The incident job MUST keep one open issue for each `(ci_workflow, ci_job, ci_branch)` key of a `CIJobTimeOverBudget` alert and post one comment on repeats, as an EVENT whose only fact is the class key. The comment SHALL hold no summary and no run time, because the body of the issue holds the summary.

#### Scenario: Repeated firing alert
- **WHEN** `run_incident_job` sees a repeating `CIJobTimeOverBudget` alert while an open issue already holds its marker
- **THEN** GitHub comment creation is called once and issue creation is called zero times

#### Scenario: An alarm that stays active for three runs
- **WHEN** `run_incident_job` runs three times, 11 minutes apart, while the alarm stays active
- **THEN** the issue is opened once, one comment is posted, and the text of that comment holds neither the summary of the issue body nor a run time
