# Tasks

## 1. Dead Code & Tests

- [x] 1.1 Write/update contract checks verifying deleted symbols are absent and remaining streams/watches work
  - Verification: `$ uv run pytest tests/ai/client/test_ai_streaming.py tests/ai/client/test_ai_client_providers_and_embeddings.py tests/core/test_validation.py tests/core/test_subprocess_env_boundary.py tests/ai/test_review_state.py tests/ai/review/test_review_admission.py tests/ai/mcp/test_mcp_dispatcher.py tests/k8s/test_k8s_service.py`
- [x] 1.2 Delete dead functions, methods, classes, and obsolete tests across streaming, validation, review state, process, informer, MCP dispatcher, and agent models
  - Verification: `$ uvx vulture src`

## 2. Documents & Specs

- [x] 2.1 Update `docs/SDLC.md` and `docs/ROUTINE_TASKS.md` to name `run_subprocess` and `extract_json_block`
  - Verification: `$ uv run devops ci docs`
- [x] 2.2 Remove stale spec requirements for `_parse_and_validate_scheme` and `can_transition` and validate OpenSpec
  - Verification: `$ uv run devops ci openspec`
