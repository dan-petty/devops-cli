## MODIFIED Requirements

### Requirement: Deduplicated issue lifecycle and triggers per workflow and repository
The step SHALL file at most one open issue per `(job, repo)` through `intake_candidate(..., filed_by="agent")` without setting priority or milestone, tracked by the hidden marker `devops-job-grade` that holds the trigger, editing once when grade or top failure classes change, and closing an issue below grade `100` after 7 consecutive `>= 80` daily checks with no efficiency signal.

#### Scenario: Plan mode, dry-run, idempotent runs, and closes
- **WHEN** `run_grade_check` runs in `plan` mode, `--dry-run`, and `on` mode across drop (`fix`), `100` (`test`), efficiency (`perf`), and 7-check recovery
- **THEN** `dry_run` makes zero requests, `plan` makes zero writes while logging planned actions, and `on` creates, edits on change only, and closes on recovery once each

### Requirement: An open grade issue ends at `too few`
The step SHALL close an open grade issue of each marker grade with one comment that names the held grade `too few` when the held grade becomes `too few`, and the next run SHALL plan no change for it. An efficiency issue SHALL wait for a run that reads a baseline.

#### Scenario: The held grade becomes `too few`
- **WHEN** an issue with marker grade `100` or `70` is open, no 3 daily checks in a row have 30 attempts, and the step runs two times in mode `on`
- **THEN** the first run posts one comment and closes the issue, and the second run plans no create, no edit and no close

## ADDED Requirements

### Requirement: The marker holds the trigger of the issue
The marker SHALL hold the trigger that filed the issue: `drop`, `grade_100`, or the resource of an efficiency issue (`tokens`, `seconds` or `cost`). An edit SHALL keep the trigger. A marker with no trigger SHALL read as `grade_100` at grade `100` and as `drop` at each other grade.

#### Scenario: A new efficiency issue
- **WHEN** a run plans the issue of a workflow whose 7-day token median is over its limit
- **THEN** the marker of the body holds `trigger=tokens`

#### Scenario: An edit of an issue with no trigger
- **WHEN** the top failure classes change, and the open issue has a marker at grade `80` with no trigger
- **THEN** the edited body has a marker with `trigger=drop`

### Requirement: A closed efficiency issue covers its resource
The step SHALL plan no new efficiency issue for a resource while the newest closed issue of the workflow for that resource covers it. The cover SHALL end when a daily check finds the 7-day median not over its limit, from the last daily check before the close on. A check with no record of the resource SHALL end no cover. Another resource SHALL get its own issue.

#### Scenario: The median stays over the limit
- **WHEN** the efficiency issue is closed, and each daily check finds the median over its limit
- **THEN** the run plans 0 creates

#### Scenario: The median falls and rises again
- **WHEN** a daily check after the close finds the median under its limit, and the newest check finds it over the limit
- **THEN** the run plans 1 create

#### Scenario: A check with no record
- **WHEN** a daily check after the close has no record of the resource, and each other check finds the median over its limit
- **THEN** the run plans 0 creates

### Requirement: An open efficiency issue closes only with a record of its resource
The step SHALL close an open efficiency issue at grade `80` or better only when the records show that the 7-day median of its resource is not over its limit. A run with no baseline SHALL plan no close and no edit of an efficiency issue. The close of an issue for a drop SHALL need no baseline.

#### Scenario: A run with no baseline
- **WHEN** an efficiency issue is open, the workflow holds grade `80` for 14 daily checks, and the run reads no baseline
- **THEN** the run plans 0 closes and 0 edits

#### Scenario: The median is under its limit
- **WHEN** the same run reads a baseline with the median under its limit
- **THEN** the run plans 1 close

#### Scenario: An issue for a drop
- **WHEN** an issue for a drop is open, and the workflow holds grade `80` for 14 daily checks
- **THEN** the run plans 1 close, with and without a baseline
