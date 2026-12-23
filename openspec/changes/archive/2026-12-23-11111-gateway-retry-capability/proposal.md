# Proposal: #11111

## Why
`GatewayCallModel` in `src/devops_cli/ai/models/gateway.py` imported the private module `pydantic_ai.models._request_timeout` and maintained a custom `FallbackModel` retry loop (`_Send`, `_last_error`). pydantic-ai now provides the public `RetryOnModelErrors` capability, which owns both retry counts and the shared `request_timeout` deadline.

## What Changes
- Replace the `FallbackModel` retry loop and private `_request_timeout` import in `src/devops_cli/ai/models/gateway.py` with `GatewayRetryCapability(RetryOnModelErrors[Any])` using `initial_delay=0.0`.
- Retry only `never_sent` errors when `request_context.streaming` is false, and `failed_before_first_event` errors when `request_context.streaming` is true.
- Keep `GatewayCallModel` as a thin `WrapperModel` holding default settings, capturing `served_model` and `served_backend`, and merging `self.settings` in `_start_request_deadline` so outer `FallbackModel` members keep their `request_timeout` (#9843).
- Attach `gateway_retry_capability(model)` in all four `Agent(...)` constructors: `src/devops_cli/ai/client/factory.py`, `src/devops_cli/roadmap/phases/agent.py`, `src/devops_cli/roadmap/phases/rebase.py`, and `src/devops_cli/roadmap/stage/stage_agent.py`.
- Accept and test that an outer `FallbackModel` (cascade or auto) is not retried by `GatewayRetryCapability` (#9843 notes no roadmap job uses these models).

## Capabilities
- `ai-agent-stream-retry`: keep the existing streaming and non-streaming retry rules using the public `RetryOnModelErrors` capability.

## Impact
Removes private pydantic-ai imports and custom retry orchestration while keeping the gateway retry behavior and served-header capture intact.

## Feasibility
Confirmed against the installed `pydantic_ai.capabilities.RetryOnModelErrors` and `tests/ai/models/test_gateway_call.py` (23 passed).

## Existing Tool Considered
`pydantic_ai.capabilities.RetryOnModelErrors` (already installed in this repository).
