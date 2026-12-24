## ADDED Requirements

### Requirement: A request whose window is full logs the wait
`RequestWindows.admit` SHALL write one log line at the info level when a wait for a shared request window starts. The line SHALL name the full window that the wait awaits, the row of the request and the expected seconds until the window has room. A wait of more than one pass SHALL write one line, and not one line for each pass.

#### Scenario: A full window logs its wait
- **WHEN** a test fills the hourly window of all requests of the installation to its limit, admits one more request inside a `request_scope` of the row `redeliver` with the fake clock of `ClockFake`, and reads the captured log
- **THEN** the log holds one line that names the window `all/hour`, the row `redeliver` and the expected seconds until the window has room

### Requirement: A wait limit of a request scope ends the wait
`request_scope` SHALL take an optional wait limit in seconds and give the block one shared wait budget that each request charges. A nested scope that sets only the repository or the row SHALL keep that budget. `RequestWindows.admit` SHALL raise `RequestWindowWaitTimeout` when the next wait slice would take the total that the budget waited past its limit. A scope with no wait limit SHALL keep the wait with no limit.

#### Scenario: A wait passes the limit
- **WHEN** a test fills the hourly window of all requests, sets a wait limit of 60 seconds in the request scope, and admits one request
- **THEN** the request raises `RequestWindowWaitTimeout` after at most 60 seconds of the fake clock, and the request took no place in the window

#### Scenario: Two requests of one scope share the limit
- **WHEN** a test sets a wait limit of 60 seconds in a request scope and admits two requests in that scope, where the first request waits 40 seconds until the window has room and the second request then must wait again
- **THEN** the first request returns, and the second request raises `RequestWindowWaitTimeout` after at most 20 more seconds of the fake clock, so the scope waited at most 60 seconds in total

#### Scenario: No sweep wait limit outside a sweep
- **WHEN** a test fills the hourly window of all requests, sets a request scope with no wait limit, and admits one request while the fake clock moves past the reset of the window
- **THEN** `admit` raises no `RequestWindowWaitTimeout` and returns after the window has room
