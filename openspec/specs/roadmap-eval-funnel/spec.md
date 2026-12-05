# roadmap-eval-funnel Specification

## Purpose

Report end-to-end roadmap item conversion by ISO-week cohort and delivery path (`G1` vs `continue`) from GitHub issue timeline events and Loki result lines via `devops roadmap eval funnel`.

## Requirements

### Requirement: Cohort of one ISO week

`devops roadmap eval funnel` SHALL group items into cohorts by the ISO week (`YYYY-Www`) of each item's latest `status/ready` label event at or after `--since`. An `unlabeled` `status/ready` event SHALL cancel an earlier `status/ready` event when the item leaves `Ready` without progressing to a forward status label (`status/planned`, `status/in-progress`, `status/in-review`, `status/blocked`).

#### Scenario: An item ready twice counts once

- **WHEN** an issue timeline records `status/ready` in ISO week 45, an `unlabeled` event of `status/ready`, and a second `status/ready` in ISO week 47, and the command runs with `--since` before week 45
- **THEN** the item appears once in cohort `YYYY-W47` and does not appear in `YYYY-W45`

### Requirement: Step path of each item

The funnel report SHALL assign path `continue` when an item's delivery PR shares its plan PR's head branch, and `G1` when branches differ or a merged plan PR precedes delivery. Both paths SHALL report `New (placed) to Ready` and `Ready to plan PR open`; `G1` adds `plan PR merged to ready delivery PR` and `ready delivery PR to merge`; `continue` adds `plan PR open to ready delivery PR` and `ready delivery PR to merge`.

#### Scenario: An item on the continue path

- **WHEN** an item timeline holds a plan pull request on branch `docs/openspec/5494-eval-funnel` and a delivery pull request on the same branch
- **THEN** the item counts in `continue` step `plan PR open to ready delivery PR` and not in `G1` step `plan PR merged to ready delivery PR`

### Requirement: Measures of each step

For every step in a cohort, the report SHALL output `n`, pass `share`, the Wilson 95% confidence interval via `wilson_interval`, the smallest change `n` can separate (half-width `(upper - lower) / 2`), and the median and `p90` durations of passed items in that cohort step.

#### Scenario: Known pass share gives known bounds

- **WHEN** a step records 8 passes in 10 completed items
- **THEN** the step reports `n=10`, `share=0.8`, Wilson bounds `0.490` and `0.943` within `0.001`, smallest change `0.227` within `0.001`, and the median and `p90` pass durations

### Requirement: An item younger than the p90 time

An item still in a step whose elapsed age is strictly less than the window-wide `p90` pass duration of that step SHALL count as `in progress`, excluded from `n` and `share`.

#### Scenario: A young item is in progress

- **WHEN** an open item remains in `Ready to plan PR open` with an age below that step's window `p90` pass duration
- **THEN** the item increments `in_progress` and does not count as a failure in `n` or `share`

### Requirement: Tokens and cost for each success

The command SHALL query Loki instant metrics over `RESULT_LINES` for `tokens`, `cost_usd_micros`, and line counts per `(repo, roadmap_job, item)`. Each step SHALL divide the cohort's summed totals by its pass count, each item SHALL report `New` to `staged` tokens (`0` when absent), and missing-line items SHALL stay in `n` with `0` totals and be counted.

#### Scenario: An item with no result line

- **WHEN** Loki returns `tokens=1000` and `cost_usd_micros=2000` for 2 of 3 cohort items and no lines for the third item
- **THEN** the third item remains in `n` with `0` tokens, each step's per-success metrics divide the summed cohort totals by the step's pass count, and the output states `1` item with no result line

### Requirement: Paced GitHub reads, option validation, JSON output, and dry-run

`devops roadmap eval funnel --since <date> [--repo <owner/name>] [--loki-url <url>] [--json] [--dry-run]` SHALL validate `--since`, `--repo`, and `service.repos` before sending any HTTP request, read GitHub via the paced `GitHubSession`, emit structured JSON with `--json`, and send 0 requests while printing its planned GitHub and Loki requests under `--dry-run`.

#### Scenario: The dry run sends no request

- **WHEN** a user runs `devops roadmap eval funnel --since 2026-11-01 --repo example/app --dry-run`
- **THEN** the command exits 0, sends 0 HTTP requests, and prints the planned GitHub and Loki queries

### Requirement: Pull requests of the repository of the item

`devops roadmap eval funnel` SHALL take the source of a cross-referenced timeline event as no plan pull request and no delivery pull request of an item when the answer names the reference as one of another repository. The command SHALL read the pull request of each reference from the same answer, with its number, title, head branch, state, draft, creation date, merge date, and its ready-for-review and convert-to-draft events.

#### Scenario: A reference from another repository

- **WHEN** the answer of a window of `example/app` holds a cross-referenced event from pull request 207 of `example/tools` with `isCrossRepository` true
- **THEN** the item has no plan pull request and no delivery pull request

#### Scenario: The number of the reference is a pull request of the repository of the item

- **WHEN** the answer of a window of `example/app` holds a cross-referenced event from pull request 207 of `example/tools` with `isCrossRepository` true, and `example/app` holds a merged pull request 207
- **THEN** the item takes no date of pull request 207 and reads no request for that number

#### Scenario: A reference from the repository of the item

- **WHEN** the answer of a window of `example/app` holds cross-referenced events from a plan pull request and from a delivery pull request of `example/app`
- **THEN** the item has that plan pull request and that delivery pull request, with their creation, ready and merge dates

#### Scenario: The caller uses the name from before a rename

- **WHEN** the caller names `example/old-app` and the answer holds a cross-referenced event from a plan pull request of `example/app`
- **THEN** the item has that plan pull request

#### Scenario: A source that names no repository

- **WHEN** the answer holds a cross-referenced event whose source names no pull request
- **THEN** the item has no plan pull request and no delivery pull request from that event, and the reader sends no request for the number of that source

### Requirement: Few requests for a window of issues

`devops roadmap eval funnel` SHALL read the funnel items of a repository's window with GraphQL searches that return 100 issues with their labeled, unlabeled and cross-referenced timeline events in one answer, and SHALL NOT send a timeline request for each issue. The command SHALL read a window whose search holds more than 1,000 results in date slices of the `updated:` qualifier, and SHALL read each issue of the window once.

#### Scenario: A window of 250 issues

- **WHEN** a unit test calls `read_repo_funnel_items` with a window of 250 issues over a fake GitHub session that counts each request
- **THEN** the reader sends at most 10 requests

#### Scenario: A window past the search limit

- **WHEN** the search answer of a window holds more than 1,000 results and the earlier date slice holds more issues
- **THEN** the reader sends the search for the earlier date slice and reads each issue of the window once

### Requirement: The same report for the same data

`devops roadmap eval funnel` MUST give the same report for the same data: each cohort, step, count, interval, duration, token and cost value stays as it is.

#### Scenario: The expected funnel reports

- **WHEN** the tests `tests/roadmap/test_job_funnel.py` and `tests/commands/test_roadmap_eval_funnel.py` run
- **THEN** each expected report is unchanged and every test passes

### Requirement: Delivery pull request comes from the closing link
The funnel SHALL take as the delivery pull request of an item the referenced pull request that closes the item.

#### Scenario: A later release pull request names the item
- **WHEN** A unit test calls `parse_issue_timeline` with three merged pull requests of the item's repository that name it, an unrelated one, the closing one and a later release, and with the number of the closing one in `closing_pulls`.
- **THEN** The returned `FunnelItem` has `delivery_pr.number` equal to the number of the pull request that closes the item.

### Requirement: A pull request that closes no item is no delivery
The funnel SHALL NOT take a referenced pull request that closes no item as the delivery pull request of that item.

#### Scenario: One pull request names two items and closes neither
- **WHEN** A unit test calls `parse_issue_timeline` for two items with one merged pull request that names both, and with an empty `closing_pulls` for each item.
- **THEN** Each returned `FunnelItem` has `delivery_pr` equal to `None`.

### Requirement: An item with a plan and a closing delivery keeps its report
The funnel SHALL keep the plan pull request, the delivery pull request and the step `ready delivery PR to merge` of an item that has one plan pull request and one delivery pull request that closes it.

#### Scenario: One plan pull request and one closing delivery pull request
- **WHEN** A unit test calls `parse_issue_timeline` with one plan pull request on one head branch and one merged delivery pull request on another head branch in `closing_pulls`, and calls `build_funnel_report` on the item.
- **THEN** The `FunnelItem` has the plan pull request as `plan_pr`, the delivery pull request as `delivery_pr` and `FunnelPath.G1` as `path`, and the report step `ready delivery PR to merge` for `FunnelPath.G1` has `n=1` and `passed=1`.

### Requirement: The window search reads the closing link of each item
The funnel MUST read the pull requests that close each item from the field `closedByPullRequestsReferences` of the issue node in the window search, with no request for each item.

#### Scenario: The search answer names the closing pull request
- **WHEN** A unit test calls `read_repo_funnel_items` with a fake session whose GraphQL search answer holds one issue node with `closedByPullRequestsReferences` that names one pull request, and whose cross-reference events name that pull request and a later release.
- **THEN** The search query that the fake session received holds `closedByPullRequestsReferences`, and the returned `FunnelItem` has the closing pull request as `delivery_pr`.
