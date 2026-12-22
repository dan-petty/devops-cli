# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests: a 408 once then success passes, a 408 on every attempt raises after the limit, and an ingest whose 408 persists exits 75
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_qdrant_request_retry.py tests/ai/rag/test_rag_ingest.py`
- [x] 1.2 Add 408 to the retried statuses, and correct the comment and the docstrings
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_qdrant_request_retry.py tests/ai/rag/test_rag_ingest.py tests/ai/rag/test_rag_qdrant.py`

## 2. Documents

- [x] 2.1 Name each retried status in the description of the retry panel
  - Verification: `$ uv run devops k8s lint k8s/devops`

## Workflow follow-up

- Pending an agent: after the release that holds this change is deployed and 24 hours pass, run `kubectl -n devops get workflow -l workflows.argoproj.io/cron-workflow=rag-ingest` and read the log of each failed run, and post in one comment on #11073 that no run failed on one single 408.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
