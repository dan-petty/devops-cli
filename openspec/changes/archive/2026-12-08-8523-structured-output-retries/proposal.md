# Proposal: #8523

## Why

Three hand-written loops resend a model request after a bad reply: the schema retry loop in `chat_structured` (`structured.py`), the metadata reflection loop in `enhance_file_metadata_with_ai` (`outlines.py`), and the empty-reply loop in `LLMClient._retry_chat_dispatch` (`unified.py`). Keeping those loops duplicates retry budgeting, adds 1.5 s of schema retry sleep, duplicates schema prompt templates and `ReplySchema` request hooks across three provider drivers, and swallows metadata enhancement failures at `DEBUG`.

## What Changes

- Replace `StructuredOutputMixin._chat_structured_dispatch` and its manual retry/repair/reflection loop with a single `build_agent` run using `NativeOutput(schema)` when the resolved model profile supports native JSON-schema output (and `PromptedOutput(schema)` otherwise, including Copilot), with `retries={'output': max_retries}`, `model_settings={'timeout': ...}`, sampling parity, spend stage tracking, cache validation/write, running-loop guard, and a capability calling `network.model_call_slot()` inside `wrap_model_request`.
- Replace `enhance_file_metadata_with_ai` feedback loop with a single `ai_client.chat_structured` call targeting `EnhancedMetadataOutput`, renaming `max_retries` to `attempts` (passing `max_retries=max(0, attempts - 1)`), making `primary_purpose` required with minimum length 5, deleting `_validate_enhanced_metadata`, and logging `AIClientError` at `WARNING`.
- Replace the empty-reply / error-payload loop in `LLMClient._retry_chat_dispatch` with `tenacity.Retrying` (`stop_after_attempt`, zero wait via `clock.sleep`), while raising `ReplyRejectedError` immediately without retrying when a caller's validator refuses a reply.
- Add `config_model(cfg, *, api_key=None)` in `factory.py` and cache the built model per `LLMClient` instance.
- Delete `ReplySchema`, `reply_schema`, `constrain_reply`, `_with_reply_schema`, `structured_output_schema.md`, `_METADATA_RETRY_TEMPLATE`, `metadata_retry_feedback.md`, `DEFAULT_STRUCTURED_RETRY_BACKOFF_SECONDS`, `backoff_seconds`, `build_schema_reflection_message`, `extract_schema_reflection`, `synthesize_fix_hint`, `SchemaViolation`, and `SchemaReflectionReport`.

## Capabilities

### Modified Capabilities

- `ai-structured-reply-constraint`: Restate the first three provider-constraint requirements so they specify selecting `NativeOutput(schema)` vs `PromptedOutput(schema)` from the model profile (with Copilot keeping schema in prompt only), replacing `ReplySchema` and `constrain_reply`. Keep the Claude-group `tool_choice: "auto"` requirement unchanged.

## Impact

- Affected modules: `ai/client/structured.py`, `ai/client/factory.py`, `ai/client/unified.py`, `ai/client/network.py`, `ai/client/{openai,claude,ollama}.py`, `ai/analyze/outlines.py`, `ai/schema_reflection.py`, `config/defaults.py`, `ai/tasks/`, `ai/knowledge_base/devops_cli/libraries/pydantic_ai.md`, `openspec/specs/ai-structured-reply-constraint/spec.md`, and the `tests/` covering structured output, retries, outlines, contracts, and refine gateway failures.

## Feasibility

- Confirmed against pinned dependencies in `pyproject.toml` (`pydantic-ai` 2.79.0 provides `NativeOutput`, `PromptedOutput`, `ToolRetryError`, `AbstractCapability.wrap_model_request`, and `retries={'output': ...}`; `tenacity` 9.1.4 provides `Retrying` and `retry_if_result`) and inspected runtime profiles of `OpenAIChatModel`, `AnthropicModel`, `OllamaModel`, `GatewayCallModel`, and `ModelFake`.

## Existing Tool Considered

- Open, maintained tools in `pyproject.toml`: `pydantic-ai` (`NativeOutput`, `PromptedOutput`, `Agent`, `AbstractCapability`) and `tenacity` (`Retrying`, `stop_after_attempt`, `retry_if_result`). Around them, this change retains only project-specific policies: reply caching, `network.model_call_slot()`, spend stage routing, provider sampling parity, and exception/telemetry mapping.
