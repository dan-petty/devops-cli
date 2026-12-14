## ADDED Requirements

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
