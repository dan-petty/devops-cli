## ADDED Requirements

### Requirement: A plan that finds its premise false returns the item
`publish` SHALL return the item to New, open no plan pull request and record `refine.next_step` as `edit` when a line of the `## Feasibility` section of the proposal starts with `Premise false`, says that the premise is false or wrong, or says that the alert no longer exists or is replaced. The comment of the return SHALL hold that line with each secret masked. The stage prompt SHALL ask for a line that starts with `**Premise false:**`.

#### Scenario: A plan that says the alert of the issue no longer exists
- **WHEN** `publish` reads a proposal whose Feasibility section says `The alert of the issue no longer exists in this tree.`
- **THEN** the item is New, the comment holds that line, and `publish` pushes no branch and opens no pull request

#### Scenario: A plan that confirms its premise
- **WHEN** `publish` reads a proposal whose Feasibility section says that the premise is confirmed
- **THEN** `publish` pushes the branch of the plan

### Requirement: The task of an alert issue names the merged changes of the alert
For an incident issue of an alert, `prepare` SHALL read the filing time of the issue and each commit of the staged commit since that time whose message names the alert, and the task of the agent SHALL hold them. The task SHALL say that the job reads no live alert. A failed read SHALL fail the item with the class `ci_infra`.

#### Scenario: A merged fix names the alert
- **WHEN** `prepare` runs for an issue of alert `GitHubSettingsDriftFailed`, and one commit since the filing time names that alert
- **THEN** the task holds the subject of that commit and no subject of a commit that does not name the alert

#### Scenario: The read of the filing time fails
- **WHEN** GitHub refuses the read of the issue
- **THEN** the item records the class `ci_infra` and the agent phase writes no output

#### Scenario: Another issue
- **WHEN** `prepare` runs for an issue with no incident marker
- **THEN** the task names no alert and `prepare` does not read the issue again

### Requirement: A plan of an alert issue names its cause
`publish` SHALL refuse as `plan_defect` the plan of an incident issue of an alert when the proposal, the design and the tasks hold no line `Cause:`, or only one that says `unknown` or `none`.

#### Scenario: A plan that only ends a failed run `Succeeded`
- **WHEN** the plan of an alert issue has no line `Cause:`
- **THEN** `publish` records `plan_defect` with a detail that names the line, and pushes no branch

#### Scenario: A plan that names its cause
- **WHEN** the plan of an alert issue has the line `Cause:` with a cause
- **THEN** `publish` pushes the branch of the plan
