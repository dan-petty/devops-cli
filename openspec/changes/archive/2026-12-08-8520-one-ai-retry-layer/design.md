# Design

## Decisions
- **Async clock seam (`clock.sleep_async`)**: Calls `sys.audit("devops_cli.clock.sleep_async", float(seconds))` and awaits `anyio.sleep(seconds)`. `tests/conftest.py` enforces real-sleep budgets on both `time.sleep` and `devops_cli.clock.sleep_async`. `ClockFake.sleep_async` records waits, advances `self._traveller` and `self._monotonic`, runs `_after_sleep()`, and yields cleanly via `await anyio.lowlevel.checkpoint()` without waiting on `_sleep_barrier`.
- **Single retry layer per client**:
  - Direct inferred remote models (`not to_gateway` and `"max_retries" not in getattr(model_obj, "unsupported_settings", ())`) merge `ModelSettings(max_retries=0)` into `model_obj._settings`, disabling SDK-level retries (`with_max_retries`).
  - `create_pydantic_ai_provider(..., gateway_caller=False)` attaches `validate_response=validate_retryable_status`, raising on `is_retryable_status_code(response.status_code)` (so `408`/`429`/`5xx` retry at the transport layer while `400`/`401`/`409` fail immediately without retry).
  - `_retries_pool_key` includes validator identity so validated and unvalidated clients never share a pooled transport.
- **Typed `StreamCutError`**: Subclasses `AIClientError` with no `__init__`, replaces `_STREAM_CUT` string matching in `is_pre_chunk_reset`, and appears in `docs/ERRORS.md` via `devops docs generate`.

## Rejected alternatives
- **Suppressing `clock-seam-deadline` in `roadmap/mcp.py`**: Rejected because `devops_cli.core.polling.StopAfterDelay` already implements `clock.monotonic` deadlines without an inline suppression.
- **Replacing Ollama SDK retries**: Rejected because Ollama uses SDK HTTP defaults without transport retries unless inferred as a direct remote provider.
