# Spec Delta

## MODIFIED Requirements

### Requirement: Pods share the request windows of an installation
`RequestWindows` SHALL count each GitHub request of an installation in a moving window of an hour for its rate-limit resource, such as `core` or `graphql`, and each request that makes content also in one window of a minute and one of an hour, with `limits` on the pool of the `ValkeyClient` under `roadmap:v1:limits`. A request SHALL take a place in each window that counts it, or wait until each of them has room. A 304 SHALL keep its place.

#### Scenario: Two pods share one hourly window
- **WHEN** two clients on one fake server each admit requests until the hourly limit of 3 is reached, and the second client is closed
- **THEN** the next request of the second client raises `ServiceStoppingError`, and both clients read 3 requests in the window

#### Scenario: A request that makes content waits for the minute window of the other pod
- **WHEN** one client admits 2 requests that make content with a minute limit of 2, and the other client admits one more
- **THEN** the other client waits more than 60 seconds of the clock fixture, each wait is at most 1 second, and the hourly content window then holds 3 requests

#### Scenario: The windows use the pool of the client
- **WHEN** a client whose fake connection records each command admits one request
- **THEN** the client sent `EVALSHA`, and the only window key is `roadmap:v1:limits:LIMITER/<installation>/core/3/1/hour`

#### Scenario: A full window of one resource
- **WHEN** the hourly window of `graphql` is full, and a client admits a request of `core`
- **THEN** the request does not wait, and the window of `core` holds 1 request

#### Scenario: A place that was taken before the record lock
- **WHEN** a block of `pre_admitted_requests(reads=1)` sends one GraphQL request and then one REST request
- **THEN** the GraphQL request asks the gate for a place of `graphql`, and the REST request uses the place of the block

### Requirement: A long wait names the full window
When a request waited 10 seconds for a shared request window, `RequestWindows.admit` SHALL write one line at the level WARNING. The line SHALL name the full window that has room last as `<scope>/<granularity>`, the installation, the row of the request scope, the seconds that the request waited and the seconds until that window has room. One wait SHALL write at most one line.

#### Scenario: A full hourly window
- **WHEN** the hourly window of `core` is full, and a request of the row `redeliver` waits until it has room
- **THEN** the log holds one line, and it names the window `core/hour` and the row `redeliver`

#### Scenario: A short wait
- **WHEN** a request waits less than 10 seconds for a window
- **THEN** the log holds no line of the wait
