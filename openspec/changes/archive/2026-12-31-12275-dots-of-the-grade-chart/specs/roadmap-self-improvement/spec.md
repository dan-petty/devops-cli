# Spec Delta

## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: Workflow grades and fix effects section in project review
The project review SHALL collect and render the `self_improvement` section (`Workflow grades and improvements`) ordered after `agentic_jobs` and before `dependencies`, evaluating linked items offline from the listing snapshot and git history without extra GitHub requests and within a 60-query telemetry budget for 20 signal lines.

#### Scenario: Offline rebuild renders section order, `<details>` tables, N.8 decisions, and N.9 limits
- **WHEN** `devops roadmap review rebuild <data.json>` renders a review containing `self_improvement` data with completed, `too few`, `pending`, `removed`, and `check the measure` rows alongside N.8 owner decisions and N.9 settings bounds/coverage rows
- **THEN** the HTML places `self_improvement` after `agentic_jobs` and before `dependencies`, includes `<details>` tables for every figure, renders N.8 and N.9 tables cleanly, and links `prometheus.runner_jobs_slo2` without duplicating the fact
