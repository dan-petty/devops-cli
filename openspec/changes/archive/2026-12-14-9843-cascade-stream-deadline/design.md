# Design: Enforce stream request_timeout inside a FallbackModel cascade

## Context

`FallbackModel.request_stream` discards the merged settings returned by `model.prepare_request` and forwards raw `model_settings` (`None` when the outer `FallbackModel` has no merged member settings) to `GatewayCallModel.request_stream`. Inside `GatewayCallModel.request_stream`, `_Send(self.wrapped, call)` wraps the raw `OpenAIChatModel` without `GatewayCallModel._defaults`, so `_Send._start_request_deadline` returned `None`.

## Decisions

1. Compute `effective_settings = merge_model_settings(self.settings, model_settings)` in both `GatewayCallModel.request` and `GatewayCallModel.request_stream` and forward `effective_settings` to the inner `FallbackModel`.
2. Preserve existing precedence (`self._defaults < self.wrapped.settings < caller model_settings`), existing single-call deadline sharing across retries, and per-send `first_event_timeout`.
