# rag-embedding-transport-retry Specification

## Purpose

The transport retry policy for embedding batches (`ReadRetryTransport`), no-wait failover across Ollama nodes, and INFO retry logging in `ReadRetryTransport`.

## Requirements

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
