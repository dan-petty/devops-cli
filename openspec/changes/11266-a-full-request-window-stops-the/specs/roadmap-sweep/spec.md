## ADDED Requirements

### Requirement: The sweep reads the smaller of the two shared request windows
`RequestWindows.remaining_ratio` SHALL give the smaller free part of the hourly window of all requests and the hourly window of the write requests. `devops roadmap sweep` SHALL read that number as the remaining ratio of its near-cap skip, so a low-priority row does not run while the write-request window is near its cap.

#### Scenario: A full write window skips a low-priority row
- **WHEN** a test fills the hourly window of the write requests near its cap while the hourly window of all requests has room, and runs a sweep with `redeliver` due and `windows.remaining_ratio` as its remaining ratio
- **THEN** `redeliver` is in `SweepResult.skipped_budget` and its step sends no request

### Requirement: A sweep row that waits too long is deferred
A sweep row SHALL wait at most 60 seconds for a shared request window. A row that waits that long SHALL end as deferred: `SweepResult.deferred` SHALL name the row, the sweep SHALL run the rows after it, and the result line of `devops roadmap sweep` SHALL name each deferred row. A deferred row SHALL NOT be a failed row of the sweep and SHALL NOT count as a failed round of its job.

#### Scenario: A full write window defers one row and keeps the sweep moving
- **WHEN** a test gives a sweep a full hourly window of the write requests and the due rows `refine` then `watch`, where the step of `refine` sends a write request that must wait more than 60 seconds and the step of `watch` sends only a read request
- **THEN** `refine` is in `SweepResult.deferred`, `watch` is in `SweepResult.ran`, and the result line of the sweep names the deferred row `refine`
