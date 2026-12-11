# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests for the exit code of the pass and of the indexer
  - Verification: `$ uv run pytest tests/ai/rag/test_rag_ingest.py tests/ai/rag/test_indexing_failure_and_resume.py`
- [x] 1.2 Exit 75 from the indexer errors and from `run_ingest_pass`, and add the backoff
  - Verification: `$ uv run pytest tests/ai/rag` and `$ argo lint --offline k8s/devops/workflowtemplate-rag-ingest.yaml`

## 2. Documents

- [x] 2.1 Update the docstring of `RagIngestError`, `docs/ERRORS.md` and the knowledge base item
  - Verification: `$ uv run devops docs check`
