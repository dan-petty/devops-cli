# Tasks

## 1. Tests First (RED)

- [x] 1.1 Write failing tests for `clock.sleep_async` fake/real waits and real-sleep budget enforcement in `tests/core/test_clock_contract.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/core/test_clock_contract.py -q`
- [x] 1.2 Write failing tests for single retry layer on OpenAI/Anthropic direct models, `validate_retryable_status`, pool key separation, System One non-validated transport, `_TransportRetryStop` default connect timeout, and Ollama zero-chunk `StreamCutError` retry
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/retries/test_pydantic_ai_retries.py tests/ai/client/test_ai_chat_reply_stream.py tests/ai/client/test_ai_streaming.py -q`

## 2. Implementation

- [x] 2.1 Add `clock.sleep_async`, update `ClockFake.sleep_async`, and audit `devops_cli.clock.sleep_async` in `tests/conftest.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/core/test_clock_contract.py -q`
- [x] 2.2 Remove `ConnectRetryPolicy.attempts`, add `validate_response` + pool keying in `http/entry.py`, pass `validate_retryable_status` and `clock.sleep_async` in `ai/retries/__init__.py` and `ai/providers/__init__.py`, and set `max_retries=0` in `_resolve_remote_inferred_model`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai tests/http tests/roadmap/test_roadmap_mcp_connect_retry.py -q`
- [x] 2.3 Add `StreamCutError`, update `ai/client/{openai,streaming}.py` and `is_pre_chunk_reset`, replace `5.0` with `DEFAULT_AI_CONNECT_TIMEOUT_SECONDS`, switch `roadmap/mcp.py` to `StopAfterDelay` + `clock.sleep_async`, and clean affected callers/tests
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/client/test_ai_chat_reply_stream.py tests/ai/client/test_ai_streaming.py tests/roadmap/test_roadmap_mcp_connect_retry.py tests/ai/test_jev_retry.py -q`

## 3. Documents and Gates

- [x] 3.1 Update `constants.py` status comment, `httpx2.md`, and `docs/TESTING.md`, and run `UV_COMPILE_BYTECODE=0 uv run devops docs generate`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
- [x] 3.2 Run tests with diff-cover >= 90%, run `UV_COMPILE_BYTECODE=0 make lint`, and verify `openspec validate 8520-one-ai-retry-layer --strict`
  - Verification: `$ UV_COMPILE_BYTECODE=0 make lint`
