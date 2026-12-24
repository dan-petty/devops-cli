## ADDED Requirements

### Requirement: A request whose window is full logs the wait
`RequestWindows.admit` SHALL write one log line at the warning level when a wait for a shared request window starts. The line SHALL name the full window that the wait awaits, the row of the request and the expected seconds until the window has room. A wait of more than one pass SHALL write one line, and not one line for each pass.

#### Scenario: A full window logs its wait
- **WHEN** a test fills the hourly window of all requests of the installation to its limit, admits one more request inside a `request_scope` of the row `redeliver` with the fake clock of `ClockFake`, and reads the captured records of the level WARNING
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

## MODIFIED Requirements

### Requirement: Pods share the request windows of an installation
`RequestWindows` SHALL count each GitHub request of an installation in one moving window of an hour, and each request that makes content also in one window of a minute and one of an hour, with `limits` on the pool of the `ValkeyClient` under `roadmap:v1:limits`. A request SHALL take a place in each window that counts it, or wait until each of them has room, a stop ends the wait, or the wait limit of its request scope ends it. A 304 SHALL keep its place.

#### Scenario: Two pods share one hourly window
- **WHEN** two clients on one fake server each admit requests until the hourly limit of 3 is reached, and the second client is closed
- **THEN** the next request of the second client raises `ServiceStoppingError`, and both clients read 3 requests in the window

#### Scenario: A request that makes content waits for the minute window of the other pod
- **WHEN** one client admits 2 requests that make content with a minute limit of 2, and the other client admits one more
- **THEN** the other client waits more than 60 seconds of the clock fixture, each wait is at most 1 second, and the hourly content window then holds 3 requests

#### Scenario: The windows use the pool of the client
- **WHEN** a client whose fake connection records each command admits one request
- **THEN** the client sent `EVALSHA`, and the only window key is `roadmap:v1:limits:LIMITER/<installation>/all/3/1/hour`
