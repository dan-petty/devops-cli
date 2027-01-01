# roadmap-renovate-repair Specification

## Purpose

Which Renovate pull request with failed checks gets an issue from the row `watch`, how many issues a repository gets, and when the row closes such an issue.

## Requirements

### Requirement: A Renovate pull request that stays red gets one issue
In mode `on` of `roadmap.renovate_repair.mode`, the row `watch` SHALL file one issue with a `fix(deps)` title for an open pull request of the Renovate App that is older than `roadmap.renovate_repair.wait_hours`, whose newest commit has a failed check or a failed commit status that GitHub shows to the App, and on which no check runs. The last failure SHALL be at least 60 minutes old. The row SHALL write nothing to the pull request or its branch.

#### Scenario: An update that is red after the wait
- **WHEN** a Renovate pull request is 7 hours old and its check failed 2 hours ago
- **THEN** the row files one issue that names the pull request, its branch and each failed check, and the next round files none

#### Scenario: A failed commit status
- **WHEN** the newest commit holds the failed commit status `renovate/artifacts`, and GitHub shows this status to the App
- **THEN** the issue names it

#### Scenario: An update that is not due
- **WHEN** the pull request is younger than the wait, a check still runs, a new run of the check passed, the failure is 59 minutes old or another account opened the pull request
- **THEN** the row files no issue

#### Scenario: The other modes
- **WHEN** the mode is `plan` or `off`
- **THEN** the row writes nothing, and in mode `plan` its log names each pull request that is due

### Requirement: An update that someone works on gets no issue
The row SHALL file no issue for a pull request with an owner label of an agent or a person, or that an open issue or another open pull request names by its number or its address. An issue of the Renovate App, such as the Dependency Dashboard, SHALL NOT count.

#### Scenario: A person names the update
- **WHEN** an open pull request of a person holds `#40` in its body and Renovate pull request 40 is due
- **THEN** the row files no issue

#### Scenario: A longer number or another repository
- **WHEN** the body holds `#401` and `other/repo#40`
- **THEN** the row files the issue for pull request 40

### Requirement: The issues of a repository have two limits
For each repository, the row SHALL file at most `roadmap.renovate_repair.max_per_day` of these issues in 24 hours, SHALL leave at most `roadmap.renovate_repair.max_open` open, and SHALL take the oldest pull request first.

#### Scenario: Three updates are due on one day
- **WHEN** three pull requests are due, with 1 issue a day and 2 open issues allowed
- **THEN** the row files one issue for the oldest, one more after 24 hours, and none after that while the two are open

### Requirement: An issue with nothing left to repair closes
The row SHALL close its open issue as completed, with one comment, when the pull request that the marker names is no longer open. It SHALL leave the issue open when it has an owner label, a Status other than New or Ready, or a recorded stage or implement unit. It SHALL ignore a marker in an issue of another author.

#### Scenario: Renovate merges the update
- **WHEN** the pull request is no longer open and no work on the issue started
- **THEN** the row closes the issue

#### Scenario: An agent works on the issue
- **WHEN** the item of the issue is In Review, or its record names an implement pull request
- **THEN** the row leaves the issue open

### Requirement: A failed write ends the round and not the row
When GitHub refuses a write of the round, the row SHALL log it and give its result. A rate limit or a refused identity SHALL end the row as for each other write.

#### Scenario: GitHub answers with HTTP 502
- **WHEN** the create of the issue fails
- **THEN** the row ends normally, and the next round files the issue
