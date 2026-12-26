# roadmap-state/coordination Specification

## Purpose

The keys that each pod of one GitHub App installation shares in `valkey-roadmap`: the moving windows of its GitHub requests, the GraphQL hold, the halt of the identity, the sentinel of the store, the clock skew of a caller and the marks of the webhook deliveries (ADR 0047).

## Requirements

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

### Requirement: A stop ends the wait for a window
After `close`, a request that would wait for a window SHALL raise `ServiceStoppingError`. After `cut`, each request SHALL raise it, also one that the windows have room for.

#### Scenario: A cut refuses a request that has room
- **WHEN** a test cuts the windows and admits one request
- **THEN** the request raises `ServiceStoppingError`, and the window holds 0 requests

### Requirement: A GraphQL hold of one pod holds each pod until its reset
`SharedState.hold_graphql` SHALL write `roadmap:v1:hold:graphql:<installation>` that expires at the reset, and SHALL move the expiry only to a later reset. `round_hold` SHALL give `graphql` while the key exists.

#### Scenario: The hold of one pod stops the rounds of the other
- **WHEN** one client holds until a reset 120 seconds away, the other client gives a reset 60 seconds earlier, and the clock then moves 121 seconds
- **THEN** the first hold is new, the earlier reset changes nothing, the other client reads `graphql` and the reset before the move, and no hold after it

### Requirement: A halt stays until a confirmed clear
`SharedState.halt` SHALL write `roadmap:v1:halt:<installation>` with no TTL and SHALL keep the first reason. `devops roadmap halt` SHALL show the reason. `devops roadmap halt --clear` SHALL delete the key only with `--confirm`, and `--dry-run` SHALL print the Valkey command and send none.

#### Scenario: A halt outlives a restart
- **WHEN** one client halts the installation two times, and a new client reads it
- **THEN** the new client reads `halt` and the first reason, its first clear gives True, its second clear gives False, and the round hold is then None

#### Scenario: The clear needs confirmation
- **WHEN** `devops roadmap halt --installation 4563 --clear` runs on a halted installation, and then the same command with `--confirm`
- **THEN** the first run exits 0, names `--confirm` and keeps the key, and the second run exits 0 and deletes the key

### Requirement: A coordination key fails closed
Each read or write of a request window, the GraphQL hold, the halt or the sentinel SHALL raise `SharedStateUnavailableError` with exit status 75 and the error code `SHARED_STATE_UNAVAILABLE` when the store does not answer. `round_hold` SHALL raise it when the store holds no `roadmap:v1:sentinel`. `write_sentinel` SHALL write the sentinel only when it is missing.

#### Scenario: A store that does not answer
- **WHEN** the fake server stops, and a test calls `round_hold`, `admit`, `clock_skew` and `clear_halt`
- **THEN** each call raises `SharedStateUnavailableError` with exit status 75

#### Scenario: A store with no sentinel
- **WHEN** a client calls `round_hold` on an empty store, then `write_sentinel` two times, then `round_hold`
- **THEN** the first call raises `SharedStateUnavailableError` with exit status 75 and the key in its details, the writes give True and False, and the last call gives None

#### Scenario: The command exits 75
- **WHEN** the store of `roadmap_state_tier()` does not answer, and `devops roadmap halt --installation 4563` runs
- **THEN** the command exits 75

### Requirement: The clock skew of a caller is measured
`SharedState.clock_skew` SHALL give the seconds by which the clock of the caller is ahead of `TIME` of the store.

#### Scenario: A caller clock 30 seconds ahead
- **WHEN** a client whose clock is 30 seconds ahead of the clock fixture measures the skew
- **THEN** the skew is 30.0 seconds

### Requirement: A delivery mark is shared and falls back to the process
`DeliveryMarks` SHALL write the mark of a delivery that a consumer accepted to `roadmap:v1:delivery:<id>:<consumer>` with a TTL of 86400 seconds, and to a local cache of the process. A read SHALL find a mark in the local cache or in the store. While the store does not answer, a mark SHALL stay in the local cache, and no call SHALL raise.

#### Scenario: Two routers share a mark
- **WHEN** one router marks a delivery for the consumer `roadmap`, and a second router reads it
- **THEN** the second router finds the mark for `roadmap`, finds none for another consumer or another delivery, and the key has a TTL of 86400

#### Scenario: The store does not answer
- **WHEN** the fake server stops, and one router marks a delivery
- **THEN** that router finds the mark, and a second router finds none

### Requirement: ValkeyClient exposes a lock factory over its connection pool
`ValkeyClient.lock` SHALL build a `valkey.lock.Lock` over the client connection pool and SHALL map lock command failures to the `ValkeyError` family.

#### Scenario: A lock command fails on a disconnected server
- **WHEN** a test creates a lock via `ValkeyClient.lock` and calls `acquire` while the test Valkey server is disconnected
- **THEN** the lock uses the client connection pool and the call raises `ValkeyConnectionError`

### Requirement: Job record writes share a Valkey record lock
When `roadmap.state.url` is set, each record writer in `GitHubRoadmapStore` SHALL acquire a Valkey lock at `RepoRef.valkey_key("lock:record", str(number))` with `timeout=60` and `thread_local=False` before its `GET`, keep the job record in the hidden issue-body block with `#4555` read-back repair, and release the lock without taking `_JOB_RECORD_LOCK`.

#### Scenario: Two record writers of one item take turns
- **WHEN** two `GitHubRoadmapStore` writers with separate `ValkeyClient` instances on one test Valkey server write marks to the same item concurrently
- **THEN** the second writer waits until the first releases the lock, both marks stay recorded in the issue body, and Valkey holds no record body or due mark

#### Scenario: Unset state URL keeps the process lock
- **WHEN** `roadmap.state.url` is unset
- **THEN** the record writer takes `_JOB_RECORD_LOCK`, sends its `PATCH`, and makes no Valkey lock call

### Requirement: Record lock renewal and ownership guard
The record lock SHALL renew every 20 seconds via `extend(60, replace_ttl=True)` while held and stop at release, and the writer SHALL check `owned()` before `PATCH`, raising `RoadmapRunError` without sending `PATCH` if ownership is lost.

#### Scenario: Renewal extends a long-held record lock and stops at release
- **WHEN** the renewal loop runs with a stub lock and a fake clock advanced by 90 seconds
- **THEN** `extend(60, replace_ttl=True)` is called at 20, 40, 60 and 80 seconds, and no call occurs after release

#### Scenario: Lost lock stops the PATCH
- **WHEN** the record lock key is deleted before the writer sends its `PATCH`
- **THEN** `owned()` returns `False`, no `PATCH` is sent, and the writer raises `RoadmapRunError`

### Requirement: Record lock admits requests first and fails closed on outage
A record writer SHALL admit its `GET` and `PATCH` in `RequestWindows` before acquiring the record lock, and SHALL raise `SharedStateUnavailableError` with exit status 75 without sending `PATCH` or taking `_JOB_RECORD_LOCK` when `valkey-roadmap` does not answer.

#### Scenario: Full request window does not hold the record lock
- **WHEN** `RequestWindows` is full and a record writer waits for admission
- **THEN** the Valkey server holds no record lock key for the item while the writer waits

#### Scenario: Record lock fails closed when Valkey does not answer
- **WHEN** `roadmap.state.url` is set and the Valkey server is disconnected during lock acquisition
- **THEN** the writer raises `SharedStateUnavailableError` with exit status 75, sends no `PATCH`, and acquires no `_JOB_RECORD_LOCK`

### Requirement: Valkey ACL users router and sweep reach the record lock key
`ROADMAP_STATE_VALKEY_ACL_TEMPLATE` SHALL grant both `router` and `sweep` a key pattern matching `RepoRef.valkey_key("lock:record", str(number))` without introducing a broad `~roadmap:v1:*` wildcard.

#### Scenario: Rendered ACL matches the record lock key for router and sweep
- **WHEN** a test builds the record lock key via `RepoRef.valkey_key` and matches it against the rendered `ROADMAP_STATE_VALKEY_ACL_TEMPLATE`
- **THEN** both `router` and `sweep` have a matching key pattern and neither holds `~roadmap:v1:*`

### Requirement: A long wait names the full window
When a request waited 10 seconds for a shared request window, `RequestWindows.admit` SHALL write one line at the level WARNING. The line SHALL name the full window that has room last as `<scope>/<granularity>`, the installation, the row of the request scope, the seconds that the request waited and the seconds until that window has room. One wait SHALL write at most one line.

#### Scenario: A full hourly window
- **WHEN** the hourly window of `core` is full, and a request of the row `redeliver` waits until it has room
- **THEN** the log holds one line, and it names the window `core/hour` and the row `redeliver`

#### Scenario: A short wait
- **WHEN** a request waits less than 10 seconds for a window
- **THEN** the log holds no line of the wait
