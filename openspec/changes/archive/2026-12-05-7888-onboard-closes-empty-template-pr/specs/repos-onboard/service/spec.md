## MODIFIED Requirements

### Requirement: Row 11 merges no pull request that adds no file
When the default branch needs no file of an open template pull request that row 9 repairs, row 9 SHALL close that pull request and row 11 SHALL be `skipped` with a reason and SHALL send no write or merge command, because a merge would only add an empty commit.

#### Scenario: A pull request that adds no file
- **WHEN** `--confirm` repairs a template pull request whose files the default branch holds, or finds an open template pull request that changes no file
- **THEN** row 9 closes the pull request, and row 11 is `skipped` with no `gh pr merge` command started

## ADDED Requirements

### Requirement: Row 9 closes a template pull request with no file difference
Row 9 SHALL close the open template pull request with `PATCH /repos/{repo}/pulls/{number}` (`{"state": "closed"}`) when its head tree equals the default branch tree after repair, end `applied` with a reason naming the pull request number and `closed`, leave pull requests with a file difference open, and leave no open template pull request for a second confirmed run.

#### Scenario: Empty template pull request is closed and second run finds none
- **WHEN** a confirmed run of row 9 finds or repairs an open template pull request whose head tree equals the default branch tree
- **THEN** row 9 sends one `PATCH /repos/{repo}/pulls/{number}` with `{"state": "closed"}`, returns `applied` naming the pull request number and `closed`, and a second confirmed run finds no open template pull request

#### Scenario: Template pull request with a file difference stays open
- **WHEN** a confirmed run of row 9 finds an open template pull request whose head tree differs from the default branch tree
- **THEN** row 9 sends no close request and the pull request stays open
