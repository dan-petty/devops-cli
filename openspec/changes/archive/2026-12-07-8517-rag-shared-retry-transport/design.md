# Design

## Decisions
- Use `ReadRetryPolicy` on `EmbeddingsEngine._get_http_client` with `methods = frozenset({"POST"})`, `attempts = max(0, max_retries) + 1`, empty `statuses` for gateway calls (per `docs/SERVICE_PATTERNS.md` CL2), and `{429, 502, 503, 504}` for direct OpenAI-compatible endpoints.
- Log retry attempts at `INFO` inside `ReadRetryTransport`'s `before_sleep` callback alongside `_close_reply` so transport retries stay observable without repeating final failure warnings.
- Handle gateway batch `TimeoutException` / `TimeoutError` in `_embed_single_openai_batch` by recording `_apply_aimd_decrease(len(batch))` and re-raising, and remove the sleep loop in `_try_query_candidate_nodes` for Ollama node failover.
- Replace Qdrant's manual retry loop in `_execute_with_retry` with iterator `tenacity.Retrying(..., reraise=True, sleep=clock_seam.sleep)` so `_get_client(force_refresh=...)` stays inside the attempt, add `ResourceExhaustedResponse` to `_is_transient_qdrant_error`, and wait `exc.retry_after_s` for 429 responses (`wait_incrementing(start=0.5, increment=0.5)` otherwise).
- Remove unused `max_attempts` and `sleep` parameters from `_execute_with_retry` and delete `DEFAULT_RAG_EMBEDDING_BACKOFF_BASE_SECONDS` and `DEFAULT_RAG_EMBEDDING_MAX_BACKOFF_SECONDS`.

## Rejected alternatives
- **Keep hand-written embedding retry and node failover loops**: Preserves duplicate retry layers and custom jitter logic.
- **Retry gateway 429/5xx in the engine**: Multiplies load across hops and works against gateway cooldowns (`docs/SERVICE_PATTERNS.md` CL2/CL3).
- **Let tenacity raise `RetryError` from Qdrant**: Breaks callers (`set_payload`, `scroll`, etc.) that inspect `str(exc)` and `_error_text(exc)` for status codes such as 404 or 503.
