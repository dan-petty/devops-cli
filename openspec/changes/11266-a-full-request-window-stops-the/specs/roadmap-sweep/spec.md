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
- **WHEN** a test fills the hourly window of the write requests and runs the real row `onboard`, whose `_guarded` turns each error into a report row
- **THEN** `onboard` is in `SweepResult.deferred` and not in `SweepResult.ran`, and `schedule.json` holds no success of `onboard`

#### Scenario: A row with a fallback
- **WHEN** a test fills the hourly window of all requests and runs the real row `watch`, whose first GraphQL query passes the wait limit
- **THEN** `watch` is in `SweepResult.deferred`, and the fake GitHub gets no REST request after the query

### Requirement: The wait limit ends a row and not one item
A row that writes its items through `write_each`, and the row `open`, SHALL end at the first `RequestWindowWaitTimeout`. Such a row SHALL NOT record the timeout as the failure of one item, and SHALL NOT try its next item. `write_each` SHALL log each failure of an earlier item before it raises the timeout.

#### Scenario: The write of one item passes the wait limit
- **WHEN** the Status sync of the row `implement` has two items to write, and the first write raises `RequestWindowWaitTimeout`
- **THEN** the second item gets no write, `implement` is in `SweepResult.deferred`, no row is in `SweepResult.failed`, the next row runs, and the command ends with status 0

#### Scenario: An earlier item failed before the timeout
- **WHEN** the Status sync of the row `implement` has two items to write, the first write fails with a `GitHubOperationError`, and the second write raises `RequestWindowWaitTimeout`
- **THEN** `implement` is in `SweepResult.deferred`, and the log holds one warning with the number of the first item and the class of its error
