# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the reason in the message and the scope of each repository.
  - Verification: `$ uv run pytest tests/ai/rag/test_rag_ingest.py -k "names_the_reason or scopes_each_repo" -n 0`
- [x] 1.2 Run each repository in `repo_scope` and name the reason of each failure in the error.
  - Verification: `$ uv run pytest tests/ai/rag/test_rag_ingest.py tests/commands/test_rag.py -n 2`

## 2. Documents

- [x] 2.1 Update the rag-ingest spec and check the documents.
  - Verification: `$ uv run devops docs check && openspec validate 8856-rag-ingest-repo-scope --strict`
