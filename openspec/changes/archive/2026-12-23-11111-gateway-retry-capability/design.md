# Design

## Decisions
- Use `retry_on=failed_before_first_event` on `RetryOnModelErrors` and reject non-`never_sent` errors inside `on_model_request_error` when `not request_context.streaming`, so streamed and non-streamed calls keep distinct retry rules.
- Set `initial_delay=0.0` because `RetryOnModelErrors` defaults to waiting up to 1 second before retry.
- Add `gateway_retry_capability(model)` to unwrap `WrapperModel` layers (such as `TaskWindowModel`) and return `GatewayRetryCapability` for `GatewayCallModel` instances.
- Wire `gateway_retry_capability(model)` into all four `Agent(...)` builders in `src/devops_cli/`.
- Override `_start_request_deadline` on `GatewayCallModel` to merge `self.settings` before calling `super()`, because `WrapperModel._start_request_deadline` ignores `self.settings` when called from an outer `FallbackModel`.
- Accept that `GatewayRetryCapability` does not retry an outer `FallbackModel` (cascade/auto) because it only sees `FallbackExceptionGroup`; #9843 notes no roadmap job uses cascade or auto models.

## Rejected alternatives
- **Keep `FallbackModel` inside `GatewayCallModel`.** Rejected because it relies on private `_request_timeout` and duplicates `RetryOnModelErrors`.
- **Add custom retry wrapping for `FallbackModel`.** Rejected because no roadmap job uses cascade/auto models and it would reintroduce the custom retry loop.
