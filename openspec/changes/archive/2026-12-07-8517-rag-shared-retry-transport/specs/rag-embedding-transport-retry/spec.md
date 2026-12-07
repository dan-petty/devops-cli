# rag-embedding-transport-retry Specification

## Purpose
The transport retry policy for embedding batches (`ReadRetryTransport`), no-wait failover across Ollama nodes, and INFO retry logging in `ReadRetryTransport`.

## ADDED Requirements

### Requirement: Gateway embedding batches do not retry HTTP status replies
The embedding engine SHALL configure its batch `http_client` with `ReadRetryPolicy` (`methods = {"POST"}`, `attempts = max(0, max_retries) + 1`, `first_wait_seconds = 0.5`, `max_wait_seconds = 10.0`, `jitter_seconds = 0.5`, `budget_seconds = 30.0`), with empty `statuses` for gateway providers so HTTP 429, 502, 503, and 504 fail after one POST and let the indexer decide, and with statuses `{429, 502, 503, 504}` for direct OpenAI-compatible APIs.

#### Scenario: Gateway 503 is not sent again
- **WHEN** the gateway answers an embedding batch POST with HTTP 503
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
