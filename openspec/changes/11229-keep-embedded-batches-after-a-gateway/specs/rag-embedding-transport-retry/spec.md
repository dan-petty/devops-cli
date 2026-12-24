## RENAMED Requirements

- FROM: `### Requirement: Gateway embedding batches do not retry HTTP status replies`
- TO: `### Requirement: Gateway embedding batches retry HTTP 429`

## MODIFIED Requirements

### Requirement: Gateway embedding batches retry HTTP 429
The embedding engine SHALL configure its batch `http_client` with a `ReadRetryPolicy` on `POST` and `attempts = max(0, max_retries) + 1`. Gateway providers SHALL use statuses `{429}`, `budget_seconds = 300.0` and `retry_after_fallback_seconds = 60.0`. Direct OpenAI-compatible APIs SHALL use statuses `{429, 502, 503, 504}`, `budget_seconds = 30.0` and no fallback wait. The transport SHALL wait at least `Retry-After` when present, else at least the fallback wait for a retried reply.

#### Scenario: Gateway 503 is not sent again
- **WHEN** the gateway answers an embedding batch POST with HTTP 503
- **THEN** the engine sends one POST and raises a transient `EmbeddingsError`

#### Scenario: Gateway 429 retries after Retry-After
- **WHEN** the gateway answers an embedding batch POST with HTTP 429 and `Retry-After: 1`, and answers HTTP 200 to the next attempt
- **THEN** the engine sends the POST again after a 1 s wait and returns the vectors with no error

#### Scenario: Gateway 429 without Retry-After waits one rate-limit window
- **WHEN** the gateway answers an embedding batch POST with HTTP 429 and no `Retry-After` header, and answers HTTP 200 to the next attempt
- **THEN** the engine sends the POST again after a 60 s wait and returns the vectors with no error

#### Scenario: Direct OpenAI-compatible API keeps its 30 s budget
- **WHEN** a direct OpenAI-compatible API answers an embedding batch POST with HTTP 429 and `Retry-After: 31`
- **THEN** the engine sends one POST and raises a transient `EmbeddingsError`
