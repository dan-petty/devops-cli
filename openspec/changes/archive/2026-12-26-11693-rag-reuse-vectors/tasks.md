# Tasks

## 1. Behavior: the key of a vector

- [x] 1.1 Write failing tests for `vector_key` in `tests/ai/rag/test_embedding_cache.py`, and for the gateway switch in `tests/ai/rag/test_embedding_disk_cache.py`.
  - Verification: `$ uv run pytest -n 0 tests/ai/rag/test_embedding_cache.py tests/ai/rag/test_embedding_disk_cache.py`
- [x] 1.2 Add `EmbeddingsEngine.vector_key`, use it for the Valkey key, and name the gateway in the model key when `ai.gateway_enabled` sends the request there.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_cache.py tests/ai/rag/test_embedding_disk_cache.py`

## 2. Behavior: the reuse of a stored vector

- [x] 2.1 Write failing tests in `tests/ai/rag/test_index_vector_reuse.py`, and for `scroll_vectors` in `tests/ai/rag/test_rag_qdrant.py`.
  - Verification: `$ uv run pytest -n 0 tests/ai/rag/test_index_vector_reuse.py`
- [x] 2.2 Add `QdrantClient.scroll_vectors`, write `vector_key` in each point, and embed only the chunks whose key the store does not hold.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/`

## 3. Documents

- [x] 3.1 Describe the reuse and the first run in `docs/cheatsheets/ai_and_rag.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
