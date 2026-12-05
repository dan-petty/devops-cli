# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for renamed commands, removed exit-2 paths, numeric `--keep-alive -1`, RAG `rag_collection_names()` / `points/query`, and `expected_path` override
  - Verification: `$ uv run pytest tests/commands/test_api_command_names.py tests/ai/test_ai_plans_configured_urls.py tests/ai/mcp/test_ai_prewarm.py -q`
- [x] 1.2 Rename `ai gateway routes` to `ai gateway model info`, fold `ai preload` into `ai prewarm`, remove `ai rag search`, and update plans, MCP exposure, and tests
  - Verification: `$ uv run pytest tests/commands/test_api_command_names.py tests/ai/test_ai_plans_configured_urls.py tests/ai/mcp/test_ai_prewarm.py tests/ai/mcp/test_ai_gateway.py -q`

## 2. Documents

- [x] 2.1 Regenerate CLI/MCP documentation, update MCP snapshot, archive OpenSpec change, and verify
  - Verification: `$ uv run devops docs generate --force && uv run devops docs check`
