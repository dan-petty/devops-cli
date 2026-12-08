# Delta Spec: qdrant-request-retry

## MODIFIED Requirements

### Requirement: A gateway or rate-limit answer gets a retry
A Qdrant operation whose request raises `ResourceExhaustedResponse` or gets 429, 502, 503 or 504 SHALL retry via `tenacity.Retrying` (`reraise=True`, up to `DEFAULT_MAX_RETRIES` attempts), waiting `retry_after_s` for `ResourceExhaustedResponse` or `wait_incrementing(start=0.5, increment=0.5)` otherwise, and SHALL raise the Qdrant error without wrapping it in `RetryError`.

#### Scenario: A proxy answers 502 one time
- **WHEN** the server in front of Qdrant answers the upsert of a batch with 502 and an HTML body, and the next upsert with success
- **THEN** `upsert_points` returns the count of the points
- **AND** the client waited 0.5 s one time, and the server got the upsert two times

#### Scenario: A rate limit or a gateway answer
- **WHEN** the server answers the upsert of a batch with 429, 503 or 504, and the next upsert with success
- **THEN** `upsert_points` returns the count of the points after one wait of 0.5 s

#### Scenario: A Qdrant 429 with Retry-After waits that duration
- **WHEN** `serving_qdrant` answers with status 429 and a `Retry-After` header
- **THEN** the client waits that `Retry-After` duration on the clock seam and sends the request again

#### Scenario: Qdrant 503 on every attempt raises QdrantClientError
- **WHEN** `serving_qdrant` answers with 503 on all `DEFAULT_MAX_RETRIES` attempts
- **THEN** the caller gets `QdrantClientError` naming `'Unexpected Response: 503'` and not `RetryError`

### Requirement: qdrant-retry-wait-uses-clock-seam
`_execute_with_retry` SHALL pass `sleep=clock_seam.sleep` to `tenacity.Retrying` and SHALL NOT call `time.sleep` directly.

#### Scenario: retry records waits on the clock fixture
- **WHEN** a Qdrant operation fails and `_execute_with_retry` runs on the clock fixture
- **THEN** the clock fixture records the wait durations and no real wall-clock time is spent

#### Scenario: retry backoff sequence is recorded in order
- **WHEN** `DEFAULT_MAX_RETRIES` (3) attempts run with the default backoff of `0.5 * attempt` between failed attempts
- **THEN** the clock fixture records waits of `0.5` and `1.0` seconds in that order
