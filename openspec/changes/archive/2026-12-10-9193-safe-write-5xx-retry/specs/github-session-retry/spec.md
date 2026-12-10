## ADDED Requirements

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
