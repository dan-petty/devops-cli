# Proposal: #8517

## Why
`src/devops_cli/ai/rag/embeddings.py` keeps two hand-written retry paths: `_post_openai_batch_with_retry` sleeps `_compute_retry_delay` and sends a gateway batch again after 429, 502, 503, or 504, and `_try_single_candidate` sleeps `_calculate_backoff_delay` between Ollama nodes on timeout. `src/devops_cli/ai/rag/indexer.py` already wraps `embed_texts` in `tenacity.Retrying`, so status replies and Ollama timeouts run two retry layers. `src/devops_cli/ai/rag/qdrant.py` `_execute_with_retry` runs a manual loop whose `_is_transient_qdrant_error` misses `ResourceExhaustedResponse` (`qdrant-client` 429 with `Retry-After`).

## What Changes
- Configure `ReadRetryPolicy` (`attempts = ai_config.max_retries + 1`, `methods = {"POST"}`, `first_wait_seconds=0.5`, `max_wait_seconds=10.0`, `jitter_seconds=0.5`, `budget_seconds=30.0`, empty `statuses` for gateway, `{429, 502, 503, 504}` for direct OpenAI-compatible APIs) on the batch client of `EmbeddingsEngine._get_http_client`.
- Delete `_post_openai_batch_with_retry`, `_compute_retry_delay`, `_try_single_candidate`, `_calculate_backoff_delay`, `_JITTER`, `DEFAULT_RAG_EMBEDDING_BACKOFF_BASE_SECONDS`, and `DEFAULT_RAG_EMBEDDING_MAX_BACKOFF_SECONDS`. Log retries at INFO in `ReadRetryTransport`.
- Call `_apply_aimd_decrease(len(batch))` when a timed-out gateway batch reaches `_embed_single_openai_batch` or when an Ollama node batch times out in `_try_query_candidate_nodes`, without sleeping between Ollama nodes.
- Replace Qdrant `_execute_with_retry` loop with `tenacity.Retrying` (`reraise=True`, `stop_after_attempt(DEFAULT_MAX_RETRIES)`, `sleep=clock_seam.sleep`), add `ResourceExhaustedResponse` to `_is_transient_qdrant_error`, and obey `retry_after_s` on 429 (`wait_incrementing(start=0.5, increment=0.5)` otherwise).
- Update `ARCHITECTURE.md`, `docs/SERVICE_PATTERNS.md`, `src/devops_cli/http/entry.py`, `src/devops_cli/ai/rag/indexer.py`, and `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`.

## Capabilities
### New Capabilities
- `rag-embedding-transport-retry`: Embedding batch transport retry policy, no-wait Ollama failover, and `ReadRetryTransport` INFO retry logging.

### Modified Capabilities
- `embedding-batch-size`: Update gateway timeout halving scenario so the call raises a transient `EmbeddingsError` and the next call sends batches of 2 texts.
- `qdrant-request-retry`: Retry Qdrant operations via `tenacity.Retrying` on the clock seam, add `ResourceExhaustedResponse` (`Retry-After`), and re-raise the Qdrant error after final attempts.

## Impact
- `src/devops_cli/ai/rag/embeddings.py`, `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/ai/rag/indexer.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/http/retry.py`, `src/devops_cli/http/entry.py`
- `ARCHITECTURE.md`, `docs/SERVICE_PATTERNS.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`
- `tests/ai/rag/*`, `tests/support/fakes/qdrant.py`, `tests/http/test_retry.py`

## Feasibility
Confirmed in `src/devops_cli/ai/rag/embeddings.py`, `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/http/retry.py`, and `qdrant_client.common.client_exceptions.ResourceExhaustedResponse` (`retry_after_s`). Blocking dependencies `#8410` and `#8508` are merged on `origin/main`.

## Existing Tool Considered
Uses `tenacity` 9.1.4 (pinned in `pyproject.toml`), `ReadRetryTransport`, and `devops_cli.core.retry_after`. Build cost beyond these existing libraries: policy configuration, Qdrant predicate, wait helper, and test updates.
