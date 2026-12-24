# rag-embedding-transport-retry Specification

## Purpose

The transport retry policy for embedding batches (`ReadRetryTransport`), no-wait failover across Ollama nodes, and INFO retry logging in `ReadRetryTransport`.

## Requirements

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

### Requirement: Ollama node failover tries each node once with no wait
The Ollama node failover SHALL try each candidate node once without sleeping between nodes and SHALL keep `embeddings.py` and `qdrant.py` free of hand-written retry loops or backoff helpers.

#### Scenario: All Ollama nodes time out
- **WHEN** all three Ollama candidate nodes time out for one batch
- **THEN** the batch is sent once to ports 11434, 11435, and 11436, and `ClockFake` records no wait

### Requirement: ReadRetryTransport logs retries at INFO
`ReadRetryTransport` SHALL close retried replies and log each retry attempt at INFO in its `before_sleep` hook.

#### Scenario: Retried HTTP request logs an INFO record
- **WHEN** `ReadRetryTransport` retries a transient failure before a later attempt succeeds
- **THEN** the logger emits an INFO record for the retry attempt and no WARNING or ERROR record
