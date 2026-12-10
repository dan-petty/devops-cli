# github-session-retry Specification

## Purpose
The GitHub session's retry of a read whose connection is lost, the write it never sends again, the page of a listing it resends, and the wait each resend takes on the identity's ledger.

## Requirements

### Requirement: A GET that loses its connection is sent again
The GitHub session SHALL send a GET again when its connection ends or fails before GitHub's answer is read, with `httpx2.RemoteProtocolError`, `httpx2.ReadError` or `httpx2.WriteError`. It SHALL send the GET at most `DEFAULT_GH_MAX_RETRIES` more times for each attempt that gidgethub makes.

#### Scenario: The first attempt loses its connection and the second answers
- **WHEN** GitHub drops the first `GET /user` with `httpx2.RemoteProtocolError`
- **AND** GitHub answers the second attempt with a login
- **THEN** the session returns the answer
- **AND** it has sent `GET /user` twice

#### Scenario: Every attempt loses its connection
- **WHEN** GitHub drops every attempt of `GET /user` with `httpx2.RemoteProtocolError`
- **THEN** the session sends `GET /user` three times
- **AND** it raises `GitHubUnreadError` whose message ends with `: RemoteProtocolError`

### Requirement: A write that loses its connection is sent once
The GitHub session SHALL NOT send a write again when its connection is lost. GitHub may have applied the write. A write that loses its connection SHALL raise `GitHubUnreadError`.

#### Scenario: A POST that loses its connection
- **WHEN** GitHub drops the connection of `POST /user/keys` with `httpx2.RemoteProtocolError`
- **THEN** the session has sent `POST /user/keys` once
- **AND** it raises `GitHubUnreadError`

### Requirement: A listing resends only the page that lost its connection
When a listing loses its connection on a page, the GitHub session SHALL send that page again. It SHALL NOT send the earlier pages again. Each item of the listing SHALL appear once.

#### Scenario: Page 3 loses its connection
- **WHEN** GitHub drops page 3 of a three-page listing with `httpx2.RemoteProtocolError`
- **AND** GitHub answers the second attempt of page 3
- **THEN** the session has sent pages 1, 2, 3 and then page 3 again
- **AND** it returns every item of the three pages once

### Requirement: A resend waits through the identity's ledger
Each resend of a GET that lost its connection SHALL pace on the ledger of the session's identity. It SHALL wait the delay that the ledger gives from `DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS`. The ledger SHALL record each wait as a throttle.

#### Scenario: A lost GET waits on the ledger
- **WHEN** GitHub drops the first `GET /user` with `httpx2.RemoteProtocolError`
- **AND** GitHub answers the second attempt
- **THEN** the session waits one time, for at least `DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS`
- **AND** the ledger of the session's identity records one throttle of that wait

### Requirement: A GET is resent after a connect failure
The GitHub session SHALL send a GET again after `httpx2.ConnectError` or `httpx2.ConnectTimeout`, with jittered backoff, at most `DEFAULT_GH_MAX_RETRIES` more times for each gidgethub attempt, after the same ledger wait.

#### Scenario: A connect timeout on the first listing request
- **WHEN** The first listing request raises `httpx2.ConnectTimeout` and the second answers page 1.
- **THEN** Intake reads the items, the session records two attempts, and the run writes no connect error.

#### Scenario: A connect error on the first attempt
- **WHEN** The first attempt of `GET /user` raises `httpx2.ConnectError` and the second answers with a user.
- **THEN** The session returns the answer, and it has sent `GET /user` twice.

#### Scenario: The connect resends stop at the retry bound
- **WHEN** Each attempt of a GET raises `httpx2.ConnectTimeout`.
- **THEN** The session sends one request and `DEFAULT_GH_MAX_RETRIES` resends for each attempt, and it raises `GitHubUnreadError`.

### Requirement: A write is not resent after a connect failure
The GitHub session MUST NOT send a write again after a connect failure.

#### Scenario: A connect timeout on a POST
- **WHEN** A POST fails with `httpx2.ConnectTimeout`.
- **THEN** The session sends one request and raises `GitHubUnreadError`.

#### Scenario: A connect error on a POST
- **WHEN** A POST fails with `httpx2.ConnectError`.
- **THEN** The session sends one request and raises `GitHubUnreadError`.

### Requirement: A request that is safe to send again is sent again after a 5xx
The GitHub session SHALL send a REST GET, HEAD, PUT, DELETE or PATCH again after one HTTP 5xx answer, at most `DEFAULT_GH_MAX_RETRIES` more times, after the ledger wait from `DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS`. The wait SHALL put no hold on the identity.

#### Scenario: A PATCH gets one 502
- **WHEN** GitHub answers the first `PATCH` of a comment with HTTP 502 and the second with HTTP 200
- **THEN** the session has sent the PATCH twice and returns the second answer

#### Scenario: A PATCH keeps getting a 502
- **WHEN** GitHub answers each `PATCH` with HTTP 502
- **THEN** the session sends it 3 times and raises `GitHubUnreadError`

### Requirement: A POST is not sent again after a 5xx
The GitHub session MUST NOT send a REST POST again after an HTTP 5xx answer, because GitHub may have created what the POST asked for.

#### Scenario: A POST gets a 502
- **WHEN** GitHub answers `POST /user/keys` with HTTP 502
- **THEN** the session has sent the POST once and raises `GitHubUnreadError`
