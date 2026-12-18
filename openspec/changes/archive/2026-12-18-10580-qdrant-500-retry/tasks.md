# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests: a 500 once then success passes, a 500 on every attempt raises after the limit
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_qdrant_request_retry.py`
- [x] 1.2 Add 500 to the retried statuses
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_qdrant_request_retry.py tests/ai/rag/test_rag_qdrant.py`

## 2. Documents

- [x] 2.1 Fix the comment of `_RETRY_STATUSES` and the docstring of `_is_transient_failure`
  - Verification: `$ uv run devops docs check`
