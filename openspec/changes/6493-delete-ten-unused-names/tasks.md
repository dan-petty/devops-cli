# Tasks

## 1. The deletion (behavior)

- [x] 1.1 Write the guard test `test_names_with_no_caller_stay_deleted`, and the test that the module keeps `PydanticEmbeddingResult`.
  - Verification: `$ uv run pytest tests/ai/rag/test_codebase_hygiene_and_shims.py -q`
- [x] 1.2 Delete the ten names, the imports that only they used and the two tests of the deleted data class.
  - Verification: `$ uv run pytest tests/ai/rag/test_codebase_hygiene_and_shims.py tests/ai/agents/test_ai_agent_capabilities.py tests/commands/test_pr.py -q && uv run ruff check src tests`

## 2. The change artifacts (documents)

- [x] 2.1 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 6493-delete-ten-unused-names --strict`
