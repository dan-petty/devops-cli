# Proposal: #8520

## Why
Direct AI providers currently stack SDK retries on top of transport connect retries, turning 3 connect attempts into 9 sends, retrying 409 conflict replies, and missing transport retries on 5xx responses when `validate_response` is not set. In addition, async retry paths sleep through unpatched `anyio.sleep` or `asyncio.sleep` rather than the core clock seam, `_TransportRetryStop` hardcodes the connect timeout, `ConnectRetryPolicy` carries an unused `attempts` field, `is_pre_chunk_reset` matches a stream-cut message string, and `RoadmapMcpToolset` uses an inline `stop_after_delay` suppression instead of `StopAfterDelay`.

## What Changes
- Add `sleep_async` on `devops_cli.core.clock`, audit it alongside `time.sleep` in `tests/conftest.py`, and fake it in `tests/support/fakes/clock.py`.
- Route async retry sleeps in `ai/retries/__init__.py`, `ai/providers/__init__.py`, and `roadmap/mcp.py` through `clock.sleep_async`, and switch `RoadmapMcpToolset` to `StopAfterDelay`.
- Wire `validate_retryable_status` on non-gateway retrying `async_http_client` providers, include validator identity in the client pool key, and set `max_retries=0` on resolved non-gateway `pydantic-ai` models whose `unsupported_settings` allow `max_retries`.
- Replace hardcoded `5.0` connect timeouts in `_TransportRetryStop` with `DEFAULT_AI_CONNECT_TIMEOUT_SECONDS`.
- Add `StreamCutError` (subclass of `AIClientError`), raise it for mid-stream cuts in `ai/client/{openai,streaming}.py`, match `isinstance(curr, StreamCutError)` in `is_pre_chunk_reset`, and remove unused `ConnectRetryPolicy.attempts` and dead parameters on `jev_retry_transport`.
- Update `constants.py` status-code comments, `httpx2.md`, `docs/TESTING.md`, and generated `docs/ERRORS.md`.

## Capabilities
- `ai-agent-stream-retry`: Single transport retry layer with status validation, `max_retries=0` on direct inferred models, async clock seam waits, and typed `StreamCutError`.

## Impact
- Prevents multiplied connect/status retries on direct AI providers while preserving gateway-caller, TypeSafe Jev, Bedrock, and Ollama SDK retry behavior.
- Makes async tenacity retries deterministic and instantaneously testable under the `clock` fixture.

## Feasibility
Confirmed against `src/devops_cli/ai/providers/__init__.py`, `src/devops_cli/ai/pydantic_ai_bridge.py`, `src/devops_cli/ai/retries/__init__.py`, `src/devops_cli/http/entry.py`, `src/devops_cli/core/clock.py`, and installed `pydantic-ai` (`BedrockConverseModel.unsupported_settings` includes `'max_retries'`; `OpenAIChatModel`/`AnthropicModel` honor `model_obj._settings['max_retries'] = 0`).

## Existing Tool Considered
Reuses installed `pydantic-ai` `AsyncHTTPX2TenacityTransport` (`validate_response`, `sleep`) and `devops_cli.core.polling.StopAfterDelay` instead of writing a custom retry loop or custom deadline predicate.
