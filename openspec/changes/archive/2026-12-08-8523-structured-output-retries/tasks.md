# Tasks

## 1. Red tests

- [x] 1.1 Give `ModelFake.chat_structured` real retry semantics and update `tests/ai/client/test_model_contract.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/client/test_model_contract.py -q`
- [x] 1.2 Add failing tests for `chat_structured` output retries, slot release, instructions, cache, loop guard, `enhance_file_metadata_with_ai`, and `LLMClient` validator/empty-reply handling
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/client/test_ai_client_structured.py tests/ai/client/test_ai_client_retries.py tests/ai/analyze/test_ai_analyze_outlines.py -q`

## 2. Implementation

- [x] 2.1 Remove `ReplySchema`, `reply_schema`, `constrain_reply`, `_with_reply_schema`, reflection/backoff helpers, and `structured_output_schema.md` / `metadata_retry_feedback.md`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run --no-sync ruff check .`
- [x] 2.2 Implement `factory.config_model`, `StructuredOutputMixin.chat_structured` over `build_agent`, `enhance_file_metadata_with_ai` over `chat_structured`, and `LLMClient._retry_chat_dispatch` over `tenacity`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai tests/roadmap tests/commands/test_analyze.py tests/review/test_review_syntax_masking.py tests/telemetry/test_consolidation_serialization.py -q`

## 3. Documents and OpenSpec

- [x] 3.1 Update `openspec/specs/ai-structured-reply-constraint/spec.md` and `src/devops_cli/ai/knowledge_base/devops_cli/libraries/pydantic_ai.md`
  - Verification: `$ npm exec --offline -- openspec validate --all --strict && UV_COMPILE_BYTECODE=0 make lint`
