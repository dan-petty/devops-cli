## MODIFIED Requirements

### Requirement: Gateway embedding batches do not retry HTTP status replies
The embedding engine SHALL configure its batch `http_client` with `ReadRetryPolicy` (`methods = {"POST"}`, `attempts = max(0, max_retries) + 1`, `first_wait_seconds = 0.5`, `max_wait_seconds = 10.0`, `jitter_seconds = 0.5`, `budget_seconds = 30.0`). Its `statuses` SHALL be empty for a gateway provider, so each status reply fails after one POST, and `{429, 502, 503, 504}` for a direct OpenAI-compatible API. Only an engine that is made with `wait_for_rate_limit` is an exception.

#### Scenario: Gateway 503 is not sent again
- **WHEN** the gateway answers an embedding batch POST with HTTP 503
- **THEN** the engine sends one POST and raises a transient `EmbeddingsError`

#### Scenario: A brain read does not wait for the rate limit
- **WHEN** the gateway answers the query embedding of a brain read with HTTP 429 and `Retry-After: 4`
- **THEN** the engine sends one POST, `ClockFake` records no wait, and the search marks its docs source as not answered

#### Scenario: Direct OpenAI-compatible API keeps its 30 s budget
- **WHEN** a direct OpenAI-compatible API answers an embedding batch POST with HTTP 429 and `Retry-After: 31`
- **THEN** the engine sends one POST and raises a transient `EmbeddingsError`

## ADDED Requirements

### Requirement: The comparison set of intake waits for the rate limit of the gateway
Intake SHALL make the engine of its comparison set with `wait_for_rate_limit`. For a gateway provider, that engine SHALL send a batch again after HTTP 429, when the `Retry-After` delay ends, or after 60 s when the reply gives none. It SHALL start no attempt 300 s or more after the first one (`reply_budget_seconds = 300.0`). It SHALL permit at least 5 attempts, also when `ai.max_retries` is smaller. A batch that gets no reply SHALL keep the 30 s budget.

#### Scenario: Gateway 429 retries after Retry-After
- **WHEN** the gateway answers an embedding batch POST with HTTP 429 and `Retry-After: 1`, and answers HTTP 200 to the next attempt
- **THEN** the engine sends the POST again after a 1 s wait and returns the vectors with no error

#### Scenario: Gateway 429 without Retry-After waits one rate-limit window
- **WHEN** the gateway answers an embedding batch POST with HTTP 429 and no `Retry-After` header, and answers HTTP 200 to the next attempt
- **THEN** the engine sends the POST again after a 60 s wait and returns the vectors with no error

#### Scenario: Two jobs share the limit of the key
- **WHEN** `ai.max_retries` is 1, and the gateway answers 4 attempts of an embedding batch POST with HTTP 429 and `Retry-After: 60`, and the fifth with HTTP 200
- **THEN** the engine sends 5 POSTs, waits 60 s four times and returns the vectors with no error

#### Scenario: A gateway batch that times out is sent once
- **WHEN** the gateway gives no reply to an embedding batch POST for the 120 s batch timeout
- **THEN** the engine sends one POST, waits no time, and raises a transient `EmbeddingsError`
