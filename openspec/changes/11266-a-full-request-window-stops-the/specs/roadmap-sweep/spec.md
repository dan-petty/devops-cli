## ADDED Requirements

### Requirement: The sweep reads the smaller of the two shared request windows
`RequestWindows.remaining_ratio` SHALL give the smaller free part of the hourly window of all requests and the hourly window of the write requests. `devops roadmap sweep` SHALL read that number as the remaining ratio of its near-cap skip, so a low-priority row does not run while the write-request window is near its cap.

#### Scenario: A full write window skips a low-priority row
- **WHEN** a test fills the hourly window of the write requests near its cap while the hourly window of all requests has room, and runs a sweep with `redeliver` due and `windows.remaining_ratio` as its remaining ratio
- **THEN** `redeliver` is in `SweepResult.skipped_budget` and its step sends no request

### Requirement: A sweep row that waits too long is deferred
A sweep row, and the orphan check before the first row, SHALL each wait at most 60 seconds in total for shared request windows. A row whose requests wait that long SHALL end as deferred: `SweepResult.deferred` SHALL name the row, the sweep SHALL run the rows after it, and the result line of `devops roadmap sweep` SHALL name each deferred row. A deferred row SHALL NOT be a failed row of the sweep and SHALL NOT count as a failed round of its job.

#### Scenario: Two waiting requests of one row pass the row limit and defer the row
- **WHEN** a test gives a sweep a full hourly window of the write requests and the due rows `refine` then `watch`, where the step of `refine` sends two write requests that each must wait 40 seconds, so each request waits less than 60 seconds but the row passes 60 seconds in total, and the step of `watch` sends only a read request
- **THEN** `refine` is in `SweepResult.deferred`, `watch` is in `SweepResult.ran`, and the result line of the sweep names the deferred row `refine`

#### Scenario: A full window holds the orphan check
- **WHEN** a test fills the hourly window of all requests, and the orphan check of a sweep sends one request that must wait longer than 60 seconds
- **THEN** `orphan_check` is in `SweepResult.deferred` after at most 60 seconds of the fake clock, and the sweep starts its first row

### Requirement: A refused wait ends the row, whatever its handlers do
After a request of a sweep row passed the wait limit, each later request of that row SHALL raise `RequestWindowWaitTimeout` at once, also when the window has room again. When the runner of the row returns although a wait was refused, the round SHALL raise the timeout before it records the success of the row. Such a row SHALL be deferred, and `schedule.json` SHALL hold no success of that round.

#### Scenario: A row whose handler keeps the timeout
- **WHEN** a test runs a stub row with `run_due_jobs` in a request scope with a wait limit, and the runner of the row catches the `RequestWindowWaitTimeout` of its last request and returns
- **THEN** `run_due_jobs` raises an error for which `deferred_by_window` is true, `schedule.json` holds no success of the row, and the failure ledger counts no round

#### Scenario: A step of the sweep that keeps the timeout
- **WHEN** a test gives a sweep a stub orphan check and a stub step of the row `refine`, and each of the two catches the timeout of its request and returns
- **THEN** `SweepResult.deferred` holds `orphan_check` and `refine`, and `SweepResult.ran` is empty

#### Scenario: A row whose fallback sends no request
- **WHEN** a test fills the hourly window of all requests and runs the real row `watch` with no open pull request, and its GraphQL query passes the wait limit
- **THEN** `watch` is in `SweepResult.deferred` and not in `SweepResult.ran`, and `schedule.json` holds no success of `watch`

#### Scenario: A row whose fallback finds room in the window
- **WHEN** a test runs the real row `watch` with one open pull request, its GraphQL query passes the wait limit, and the window has room again before the REST fallback starts
- **THEN** `watch` is in `SweepResult.deferred`, and the fake GitHub gets no request

### Requirement: The wait limit ends a row and not one item
A row that writes its items through `write_each`, and the row `open`, SHALL end at the first `RequestWindowWaitTimeout`. Such a row SHALL NOT record the timeout as the failure of one item, and SHALL NOT try its next item.

#### Scenario: The write of one item passes the wait limit
- **WHEN** the Status sync of the row `implement` has two items to write, and the first write raises `RequestWindowWaitTimeout`
- **THEN** the second item gets no write, `implement` is in `SweepResult.deferred`, no row is in `SweepResult.failed`, the next row runs, and the command ends with status 0

### Requirement: The log names a failed item when it fails
When a write of `write_each` fails for an item, or the cleanup or the stage round cannot read the plan pull request of an item, the log SHALL get one warning at that time. The warning SHALL hold the number of the item, the error class and the masked reason. An error that ends the row later SHALL NOT hide the failure.

#### Scenario: An earlier pass failed before the timeout
- **WHEN** the row `implement` runs `sync_statuses` and then `clear_closed_issues`, the first pass fails for one item with a `GitHubOperationError`, and the second pass raises `RequestWindowWaitTimeout`
- **THEN** `implement` is in `SweepResult.deferred`, and the log holds one warning with the number of that item and the class of its error

#### Scenario: An earlier read failed before the timeout
- **WHEN** the row `cleanup` reads the plan pull requests of two items, the first read gets HTTP 422, and the second read raises `RequestWindowWaitTimeout`
- **THEN** `cleanup` is in `SweepResult.deferred`, and the log holds one warning with the number of the first item and the class of its error

#### Scenario: A round with a failed item and no timeout
- **WHEN** the same item fails and no request passes the wait limit
- **THEN** the row is in `SweepResult.failed`, and the log names the error of the item in one WARNING line and in the one ERROR line of the row
