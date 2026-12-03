## ADDED Requirements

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

## MODIFIED Requirements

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
