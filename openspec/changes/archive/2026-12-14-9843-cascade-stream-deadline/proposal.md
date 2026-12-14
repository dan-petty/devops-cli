# Enforce stream request_timeout for GatewayCallModel inside a FallbackModel cascade

## Why

When a `GatewayCallModel` runs as a member of an outer `FallbackModel` (used by `cascade` and `auto` model paths), `FallbackModel.request_stream` passes the caller's unmerged `model_settings` (`None`), so the inner `_Send` wrapper did not see `GatewayCallModel.settings` and dropped the `request_timeout` deadline on stalled streams (#9843).

## What Changes

- Merge `self.settings` underneath caller `model_settings` (`merge_model_settings(self.settings, model_settings)`) in `GatewayCallModel.request` and `GatewayCallModel.request_stream` so every send sees the model's `request_timeout`, `first_event_timeout`, `max_retries: 0`, and `max_tokens` even inside an outer `FallbackModel`.
- Add a fail-first regression test in `tests/ai/models/test_gateway_call.py` proving a stalled stream on a cascade member raises `ModelRequestTimeout` at its `request_timeout`.

## Existing Tool Considered

Uses `pydantic_ai`'s existing `merge_model_settings` and `FallbackModel` deadline plumbing without adding any dependency.

## Impact

- `src/devops_cli/ai/models/gateway.py`
- `tests/ai/models/test_gateway_call.py`
- `openspec/specs/ai-agent-stream-retry/spec.md`
