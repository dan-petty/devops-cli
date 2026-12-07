# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for gateway no-retry on 503, no-wait Ollama failover, Qdrant `Retry-After` 429, Qdrant 503 `QdrantClientError`, and `set_payload` over `serving_qdrant`
  - Verification: `$ uv run pytest tests/ai/rag/test_embedding_batching.py tests/ai/rag/test_embedding_provider_failures.py tests/ai/rag/test_qdrant_request_retry.py tests/ai/rag/test_rag_qdrant.py -q`
- [x] 1.2 Implement shared transport retry in `src/devops_cli/ai/rag/embeddings.py`, `tenacity.Retrying` in `src/devops_cli/ai/rag/qdrant.py`, INFO logging in `src/devops_cli/http/retry.py`, and remove backoff defaults
  - Verification: `$ uv run pytest tests/http/test_retry.py tests/ai/rag -q`
- [x] 1.3 Update existing provider, spend, and batching tests for the new contract
  - Verification: `$ uv run pytest tests/http/test_retry.py tests/ai/rag -q`

## 2. Documents

- [x] 2.1 Update `ARCHITECTURE.md`, `docs/SERVICE_PATTERNS.md`, `http/entry.py`, `indexer.py`, and `rag_context_indexing.md`, validate OpenSpec, and run `make lint`
  - Verification: `$ npm exec --offline -- openspec validate --all --strict && make lint`
