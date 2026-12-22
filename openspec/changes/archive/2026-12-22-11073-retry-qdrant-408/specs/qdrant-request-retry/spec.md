## MODIFIED Requirements

### Requirement: A gateway or rate-limit answer gets a retry
A Qdrant operation whose request raises `ResourceExhaustedResponse` or gets 408, 429, 500, 502, 503 or 504 SHALL retry via `tenacity.Retrying` (`reraise=True`, up to `DEFAULT_MAX_RETRIES` attempts), waiting `retry_after_s` for `ResourceExhaustedResponse` or `wait_incrementing(start=0.5, increment=0.5)` otherwise, and SHALL raise the Qdrant error without wrapping it in `RetryError`.

#### Scenario: A proxy answers 502 one time
- **WHEN** the server in front of Qdrant answers the upsert of a batch with 502 and an HTML body, and the next upsert with success
- **THEN** `upsert_points` returns the count of the points
- **AND** the client waited 0.5 s one time, and the server got the upsert two times

#### Scenario: A rate limit or a gateway answer
- **WHEN** the server answers the upsert of a batch with 429, 503 or 504, and the next upsert with success
- **THEN** `upsert_points` returns the count of the points after one wait of 0.5 s

#### Scenario: A Qdrant 500 one time
- **WHEN** the server answers the upsert of a batch with 500, and the next upsert with success
- **THEN** `upsert_points` returns the count of the points after one wait of 0.5 s

#### Scenario: A Qdrant 408 one time
- **WHEN** the server answers the upsert of a batch with 408, and the next upsert with success
- **THEN** `upsert_points` returns the count of the points after one wait of 0.5 s

#### Scenario: A Qdrant 429 with Retry-After waits that duration
- **WHEN** `serving_qdrant` answers with status 429 and a `Retry-After` header
- **THEN** the client waits that `Retry-After` duration on the clock seam and sends the request again

#### Scenario: Qdrant 503 on every attempt raises QdrantClientError
- **WHEN** `serving_qdrant` answers with 503 on all `DEFAULT_MAX_RETRIES` attempts
- **THEN** the caller gets `QdrantClientError` naming `'Unexpected Response: 503'` and not `RetryError`

#### Scenario: Qdrant 500 on every attempt raises QdrantClientError
- **WHEN** `serving_qdrant` answers with 500 on all `DEFAULT_MAX_RETRIES` attempts
- **THEN** the caller gets `QdrantClientError` naming `'Unexpected Response: 500'` after the limit

#### Scenario: Qdrant 408 on every attempt raises QdrantClientError
- **WHEN** `serving_qdrant` answers with 408 on all `DEFAULT_MAX_RETRIES` attempts
- **THEN** the caller gets `QdrantClientError` naming `'Unexpected Response: 408'` after the limit

## REMOVED Requirements

### Requirement: Each other error status ends the operation at once
**Reason**: It lists 408 as a status that gets no retry.
**Migration**: The requirement "A refusal ends the operation at once" replaces it.

## ADDED Requirements

### Requirement: A refusal ends the operation at once
A Qdrant operation whose request gets an answer with an error status that the requirement "A gateway or rate-limit answer gets a retry" does not list, such as 400, 401, 403 or 404, SHALL raise its error after one attempt, with no wait. The status alone SHALL decide: a word in the answer, such as "Timeout" in the body of a 400, SHALL NOT make the answer transient.

#### Scenario: Qdrant answers 400
- **WHEN** the server answers the upsert of a batch with 400
- **THEN** `upsert_points` raises `QdrantClientError` with the text `Unexpected Response: 400`
- **AND** the client did not wait, and the server got the upsert one time

#### Scenario: The body of a refusal holds the word Timeout
- **WHEN** the server answers the upsert of a batch with 400, 401, 403 or 404 and a body that holds "Timeout"
- **THEN** `upsert_points` raises `QdrantClientError` after one attempt and no wait
