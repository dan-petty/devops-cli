# roadmap-grade-check Specification

## Purpose

Define the daily `grade-check` roadmap step that tracks workflow held grades with hysteresis, manages one deduplicated issue per workflow and repository, and replaces the 80% hold rule in job success documentation.

## Requirements

### Requirement: Held grade enters after 3 checks and exits on Wilson upper bound
`grade_check` SHALL promote a workflow's held grade to floor `F` only after 3 consecutive daily checks with at least 30 attempts and ratio `p >= F`, and SHALL exit `F` only when the Wilson 95% upper bound falls below `F`.

#### Scenario: Entry, hold, and exit of floor 80
- **WHEN** a workflow records 3 daily checks with `p = 0.82` and 30+ attempts, then an upper bound of `0.81`, then `0.75`
- **THEN** the held grade enters `80` after the 3 checks, remains `80` at `0.81`, and falls at `0.75`

### Requirement: Deduplicated issue lifecycle and triggers per workflow and repository
The step SHALL file at most one open issue per `(job, repo)` through `intake_candidate(..., filed_by="agent")` without setting priority or milestone, tracked by the hidden marker `devops-job-grade` that holds the trigger, editing once when grade or top failure classes change, and closing an issue below grade `100` after 7 consecutive `>= 80` daily checks with no efficiency signal.

#### Scenario: Plan mode, dry-run, idempotent runs, and closes
- **WHEN** `run_grade_check` runs in `plan` mode, `--dry-run`, and `on` mode across drop (`fix`), `100` (`test`), efficiency (`perf`), and 7-check recovery
- **THEN** `dry_run` makes zero requests, `plan` makes zero writes while logging planned actions, and `on` creates, edits on change only, and closes on recovery once each

### Requirement: Settings, CLI result line, CronWorkflow, and job-success documentation
`roadmap.grade_check.mode` (`RowMode`) SHALL default to `"plan"`, `devops roadmap step grade-check` SHALL log a `job=grade_check` result line, an Argo `CronWorkflow` SHALL run the step every 6 hours (`15 */6 * * *`) while each run builds one 7-day snapshot for each of 14 days so that a run counts a day once, a run that finds no change SHALL write no comment and no issue update, and `docs/roadmap/job-success.md` SHALL document the held-grade rule instead of the 80% rule.

#### Scenario: Settings, CronWorkflow, and docs tests pass
- **WHEN** tests run `pytest tests/docs/test_docs.py`, `kube-linter`, and `tests/roadmap/test_job_result.py`
- **THEN** all checks pass with `roadmap.grade_check.mode` validated as `RowMode` and `docs/roadmap/job-success.md` stating the held-grade rule

#### Scenario: Two runs on one day
- **WHEN** the step runs at 05:15 and at 11:15 on one day with the same result lines
- **THEN** each run builds 14 snapshots 1 day apart, the held grade is the same, and the second run edits no issue

### Requirement: Grade-check logs setup failures and plans the Loki URL
`run_grade_check` SHALL emit one `grade_check` result line with `result=failed` and re-raise when setup (`resolve_loki_url` or `get_github_session`) raises `DevOpsCLIError`, and `dry_run_grade_check` SHALL plan the Loki query with `GET <loki_url>/loki/api/v1/query?...` from `--loki-url` or `loki.url` rather than `api.github.com`.

#### Scenario: Setup failure emits result=failed before raising
- **WHEN** `resolve_loki_url()` raises `KubernetesLoggingError` or `get_github_session()` raises `DevOpsCLIError` during `run_grade_check`
- **THEN** one `grade_check` result line with `result=failed` is logged and the exception is re-raised

#### Scenario: Dry-run plans configured Loki endpoint
- **WHEN** `devops roadmap step grade-check -R dan-petty/devops-cli --loki-url http://loki.example.invalid:3100 --dry-run` executes
- **THEN** the output prints `GET http://loki.example.invalid:3100/loki/api/v1/query` and does not include `api.github.com/loki`

### Requirement: A closed grade-100 issue covers its period
The step SHALL plan no new grade-100 issue while the newest closed issue of the workflow with marker grade `100` is in the current grade-100 period. A new period SHALL start when a daily check after the close misses a first pass, or when the workflow returns to grade `100` from another held grade after the close.

#### Scenario: Closed after the last missed first pass
- **WHEN** a workflow holds grade `100`, and its grade-100 issue closed after the last daily check that missed a first pass
- **THEN** the run plans no create

#### Scenario: A first pass is missed after the close
- **WHEN** a daily check after the close misses a first pass, and the workflow then holds grade `100` again
- **THEN** the run plans one create

#### Scenario: The grade returns from `too few`
- **WHEN** the held grade becomes `too few` after the close, and the newest daily check enters grade `100` again
- **THEN** the run plans one create

### Requirement: An open grade issue ends at `too few`
The step SHALL close an open grade issue of each marker grade with one comment that names the held grade `too few` when the held grade becomes `too few`, and the next run SHALL plan no change for it. An efficiency issue SHALL wait for a run that reads a baseline.

#### Scenario: The held grade becomes `too few`
- **WHEN** an issue with marker grade `100` or `70` is open, no 3 daily checks in a row have 30 attempts, and the step runs two times in mode `on`
- **THEN** the first run posts one comment and closes the issue, and the second run plans no create, no edit and no close

### Requirement: A run shows its baseline read
Each run SHALL give the number of workflows with a recorded 28-day baseline as `baselines` in its JSON line. A run that reads no baseline SHALL log one warning line that names the repository and the cause: no `prometheus.url`, or no recorded series.

#### Scenario: No address or no series
- **WHEN** the step runs with no Prometheus address, and again with a Prometheus reply that holds no series
- **THEN** each run logs one warning line with its cause, gives `"baselines":0`, and ends with `result=checked`

#### Scenario: The Workflow has the address
- **WHEN** `uv run pre-commit run argo-lint --all-files --hook-stage manual` and `uv run pre-commit run kubeconform --all-files --hook-stage manual` check WorkflowTemplate `grade-check` with `DEVOPS_CLI_PROMETHEUS_URL`
- **THEN** both commands pass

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

### Requirement: A grade-check edit keeps the job record and job blocks
When grade-check confirms a body edit, the issue SHALL keep its job record, its refine section and its alternatives block.

#### Scenario: A grade-check run on an issue with job blocks
- **WHEN** an open grade-check issue holds a record block, a refine section and an alternatives block, and the grade-check step confirms an edit
- **THEN** the resulting body holds the record block, the refine section and the alternatives block, and the store records one body write

### Requirement: Grade-check text sits between markers
The grade-check body SHALL wrap its grade marker, measures and failure classes between a grade-check start marker and a grade-check end marker, so an edit replaces only that text and keeps the job blocks after the end marker.

#### Scenario: A grade-check edit keeps job blocks after the grade text
- **WHEN** an open grade-check issue has job blocks after its grade text, and the held grade or the top failure classes change
- **THEN** the new body holds the same job blocks and the grade text sits between the grade-check start marker and the grade-check end marker

### Requirement: Grade-check body edits go through the roadmap store
The grade-check writer SHALL write body edits through the roadmap store, which keeps the record block and takes the record lock, and SHALL NOT send them through the GitHub client body update.

#### Scenario: A confirmed grade-check edit
- **WHEN** the grade-check step confirms an edit of an open issue
- **THEN** the store records one `write_issue_body` call for the issue and the fake GitHub client records no `update_issue_body` call
