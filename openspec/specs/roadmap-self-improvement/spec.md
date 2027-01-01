# roadmap-self-improvement Specification

## Purpose

Tracks workflow grades, tool friction rankings, before/after fix effect evaluations, open owner decisions, and live configuration limits & coverage in `devops roadmap review` (#5219).

## Requirements

### Requirement: Workflow grades and fix effects section in project review
The project review SHALL collect and render the `self_improvement` section (`Workflow grades and improvements`) ordered after `agentic_jobs` and before `dependencies`, evaluating linked items offline from the listing snapshot and git history without extra GitHub requests and within a 60-query telemetry budget for 20 signal lines.

#### Scenario: Offline rebuild renders section order, `<details>` tables, N.8 decisions, and N.9 limits
- **WHEN** `devops roadmap review rebuild <data.json>` renders a review containing `self_improvement` data with completed, `too few`, `pending`, `removed`, and `check the measure` rows alongside N.8 owner decisions and N.9 settings bounds/coverage rows
- **THEN** the HTML places `self_improvement` after `agentic_jobs` and before `dependencies`, includes `<details>` tables for every figure, renders N.8 and N.9 tables cleanly, and links `prometheus.runner_jobs_slo2` without duplicating the fact

### Requirement: Open owner decisions include only open devops-study items
The project review SHALL include `devops-study` rows in `owner_decisions` only for issues in the listing snapshot whose state is `open` and that are not pull requests.

#### Scenario: Closed issues with devops-study lines are excluded from owner decisions
- **WHEN** `evaluate_self_improvement` runs on a `ListingSnapshot` containing one open issue with a `devops-study` line, one closed issue with a `devops-study` line, and one open pull request with a `devops-study` line
- **THEN** `owner_decisions` contains the `devops-study` row only for the open issue and omits the closed issue and the pull request

### Requirement: The self-improvement probe records a failed read as an error
The self-improvement probe SHALL record each failed Prometheus retention, ConfigMap change or Loki read as an entry with `status` `error`, the probe name (`prometheus`, `configmap` or `loki`) and the first line of the `DevOpsCLIError` message. It SHALL set the measurement of the failed probe to `None`, continue the other probes, and add no error entry when a read succeeds.

#### Scenario: Prometheus retention query raises DevOpsCLIError
- **WHEN** a test calls `_probe_retention_and_config` with a Prometheus query function that raises `DevOpsCLIError("prometheus down")` for the retention query
- **THEN** the probe result has an error entry with status `error`, probe `prometheus` and message `prometheus down`, and its Prometheus lowest timestamp is `None`

#### Scenario: ConfigMap read raises DevOpsCLIError
- **WHEN** a test calls `_probe_retention_and_config` with a Prometheus query function that returns a lowest timestamp for the retention query and raises `DevOpsCLIError("configmap denied")` for the ConfigMap query, with a review namespace
- **THEN** the probe result has an error entry with status `error`, probe `configmap` and message `configmap denied`, and its ConfigMap change count is `None`, not `0`

#### Scenario: Loki query raises DevOpsCLIError
- **WHEN** a test calls `_probe_retention_and_config` with a Loki query function that raises `DevOpsCLIError("loki down")`
- **THEN** the probe result has an error entry with status `error`, probe `loki` and message `loki down`, and its Loki probe value is `None`

#### Scenario: All probes succeed
- **WHEN** a test calls `_probe_retention_and_config` with query functions that return a lowest timestamp, a ConfigMap count of 2 and a Loki value, with a review namespace
- **THEN** the probe result holds the measured timestamp, count `2` and Loki value, and its error list is empty

#### Scenario: A failed ConfigMap count adds no live-configmap row or config flag
- **WHEN** `evaluate_self_improvement` runs with a ConfigMap query that raises `DevOpsCLIError`, and a linked item is present
- **THEN** the review stores the `configmap` error entry, its `config_changes` holds no `live-configmap` row, and the effect row has no `config changed` flag

### Requirement: The self-improvement section renders probe errors
The review data SHALL store the probe error entries in `probe_errors` of `SelfImprovementReview`. The rendered self-improvement section SHALL show each entry in a `Probe errors` table with its status, probe name and reason.

#### Scenario: The rendered section shows a probe error
- **WHEN** a test renders the review page from data whose `self_improvement.probe_errors` holds an entry with status `error`, probe `prometheus` and message `prometheus down`
- **THEN** the HTML holds a `Probe errors` table with `error`, `prometheus` and `prometheus down`

#### Scenario: No probe errors adds no table
- **WHEN** a test renders the review page from data whose `self_improvement.probe_errors` is empty
- **THEN** the HTML holds no `Probe errors` table

### Requirement: An interval chart draws each point and its interval
An interval chart of the review page SHALL draw one point and one 95% interval for each row that has a result, in the row of its name. The interval SHALL be of the value at the point. It SHALL draw no mark for a row with too few attempts or with no interval, also for a row of the previous window. The table view SHALL list such a row too, up to its row limit. The tooltip SHALL be of the row under the pointer.

#### Scenario: Three graded jobs and one job with too few attempts
- **WHEN** a browser opens a review page with three graded jobs and one job with the verdict "too few"
- **THEN** each of the three jobs has its point and its interval inside the chart area, in the row with its name
- **AND** the chart has no row for the fourth job, and the table view holds four rows

#### Scenario: A job had too few attempts in the previous window
- **WHEN** the page has the grades of the previous window, and one of its jobs has the verdict "too few"
- **THEN** the chart has no row for this job of the previous window

#### Scenario: Two jobs have the same ratio
- **WHEN** two jobs have the ratio 100%, and the pointer is on the point of the second one
- **THEN** the tooltip names the second job, with its ratio and its interval

### Requirement: The efficiency rows keep only a job graded 80 or better
The project review SHALL add a job to the efficiency rows (`Efficiency at job grade 80 or better`) only when its grade is a number of `_EFFICIENCY_MIN_GRADE` (80) or more. The grade rows and the failure-mode rows SHALL keep every workflow.

#### Scenario: A job graded below 60 has no efficiency row
- **WHEN** the project review collects its rows from a grade report that holds a job whose grade is `<60`
- **THEN** the efficiency rows hold no entry for that job, and its grade row is present

#### Scenario: A job graded too few has no efficiency row
- **WHEN** the project review collects its rows from a grade report that holds a job whose grade is `too few`
- **THEN** the efficiency rows hold no entry for that job

#### Scenario: A job graded 80, 90 or 100 has an efficiency row
- **WHEN** the project review collects its rows from a grade report that holds jobs graded `80`, `90` and `100`
- **THEN** the efficiency rows hold one entry for each of those jobs

### Requirement: Record self-improvement interventions that were not read
The project review SHALL record `SelfImprovementReview.interventions_not_read` as true when
`evaluate_self_improvement` has no listing snapshot, and as false when it has one.

#### Scenario: No listing snapshot
- **WHEN** `evaluate_self_improvement` runs with `snapshot=None`
- **THEN** the review has `interventions_not_read` equal to true

#### Scenario: A listing snapshot is present
- **WHEN** `evaluate_self_improvement` runs with a listing snapshot
- **THEN** the review has `interventions_not_read` equal to false

### Requirement: Show unread self-improvement interventions as Not known
The line "Evals & quality" of the review page SHALL have the state "Not known" when the self
improvement data has `interventions_not_read` true and no quality item is failed or warned, and it
SHALL say that the interventions were not read. It SHALL keep a failed or warned state when one also
exists, and it SHALL still say that the interventions were not read.

#### Scenario: A quality grade with unread interventions
- **WHEN** a review has a workflow grade of 90, no quality item fails or warns, and
  `interventions_not_read` is true
- **THEN** the line "Evals & quality" has the state "Not known" and says that the interventions were
  not read

#### Scenario: A failed grade with unread interventions
- **WHEN** a review has a workflow grade of 50 and `interventions_not_read` is true
- **THEN** the line "Evals & quality" has the state "Warn" and says that the interventions were not
  read

#### Scenario: Failed tool calls with no grade and unread interventions
- **WHEN** a review has no workflow grade, `interventions_not_read` is true, and less than 90 % of the
  agentic tool calls succeeded
- **THEN** the line "Evals & quality" has the state "Warn", gives the share of the tool calls that
  succeeded, and says that the interventions were not read

### Requirement: A stored review without the unread field loads
Stored self-improvement data with no `interventions_not_read` field SHALL load with
`interventions_not_read` equal to false, and the line "Evals & quality" SHALL render without an
error.

#### Scenario: Old stored self-improvement data
- **WHEN** `devops roadmap review rebuild` loads a stored `data.json` whose `self_improvement`
  object has no `interventions_not_read` field
- **THEN** the review has `self_improvement.interventions_not_read` equal to false, and the page
  renders with no error
