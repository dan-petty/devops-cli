# roadmap-git-network/limits Specification

## Purpose

Limit and retry the git calls of the Service that read GitHub, and end a network failure that stays as the handled class `network`, so a short outage of GitHub neither holds a row for minutes nor suspends it.

## Requirements

### Requirement: Git calls to GitHub are limited and retried
The Service SHALL run each `git fetch` and `git ls-remote` that reads GitHub with `http.lowSpeedLimit`, `http.lowSpeedTime` and a timeout, and SHALL try the call again twice, after 2 and 4 seconds, when a network failure ends it. A network failure that stays SHALL end the row with the failure class `network`, which the Service logs as a warning with `severity=handled`, and which SHALL NOT count toward the suspension of the row.

#### Scenario: Network failure that stays
- **WHEN** The test `test_a_failure_that_stays_after_2_retries_raises_the_network_class` in `tests/git/test_git_network.py` runs 3 failed calls
- **THEN** the call raises `GitNetworkError` with the class `network` after 2 waits of 2 and 4 seconds

#### Scenario: Failed rounds suspend no row
- **WHEN** The test `test_failed_network_rounds_in_a_row_suspend_no_row` in `tests/roadmap/test_roadmap_network_failure.py` counts 4 network failures of one row
- **THEN** the row is not suspended
