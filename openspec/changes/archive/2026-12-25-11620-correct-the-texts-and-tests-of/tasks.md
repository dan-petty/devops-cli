# Tasks

## 1. The tests (behavior)

- [x] 1.1 In `tests/commands/test_ai_rag_ingest_rate_limit.py`, use 160 files in the test of the down gateway, and add a test that runs `devops ai rag index` against two 429 replies. The first one fails with `_FAILED_BATCHES_IN_A_ROW = 1000`, the second one with a wait in the engine of the command.
  - Verification: `$ uv run pytest -n 0 --no-cov tests/commands/test_ai_rag_ingest_rate_limit.py`

## 2. The texts

- [x] 2.1 Correct `ARCHITECTURE.md` (the rule on service clients), the RAG article of the knowledge base, `docs/SERVICE_PATTERNS.md` (CL2), `k8s/README.md` (row `RagIngestBehind` and section "RAG ingest"), the comment in `src/devops_cli/ai/rag/indexer.py` and the spec `rag-ingest`.
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
