## RENAMED Requirements

- FROM: `### Requirement: Gateway embedding batches do not retry HTTP status replies`
- TO: `### Requirement: Gateway embedding batches retry HTTP 429`

## MODIFIED Requirements

### Requirement: Gateway embedding batches retry HTTP 429
The embedding engine SHALL configure its batch `http_client` with `ReadRetryPolicy` (`methods = {"POST"}`, `attempts = max(0, max_retries) + 1`, `first_wait_seconds = 0.5`, `max_wait_seconds = 10.0`, `jitter_seconds = 0.5`, `budget_seconds = 300.0`), with statuses `{429}` for gateway providers and statuses `{429, 502, 503, 504}` for direct OpenAI-compatible APIs. The transport SHALL wait at least the `Retry-After` delay when the reply gives one.

#### Scenario: Gateway 503 is not sent again
- **WHEN** the gateway answers an embedding batch POST with HTTP 503
- **THEN** the engine sends one POST and raises a transient `EmbeddingsError`

#### Scenario: Gateway 429 retries after Retry-After
- **WHEN** the gateway answers an embedding batch POST with HTTP 429 and `Retry-After: 1`, and answers HTTP 200 to the next attempt
- **THEN** the engine sends the POST again after a 1 s wait and returns the vectors with no error
