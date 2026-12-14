# ai-agent-stream-retry Specification Delta

## ADDED Requirements

### Requirement: GatewayCallModel enforces request_timeout inside a FallbackModel cascade
`GatewayCallModel.request_stream` SHALL merge its own model settings with caller `model_settings` before starting deadlines and delegating to inner sends so that a stalled stream on a member of an outer `FallbackModel` raises `ModelRequestTimeout` at its `request_timeout`.

#### Scenario: Cascade member stalls after its first event
- **WHEN** an outer `FallbackModel` wraps two `GatewayCallModel` instances with `request_timeout=0.3` and the first member stalls after yielding its first SSE event
- **THEN** the streamed agent run raises `ModelRequestTimeout` with `setting="request_timeout"` and `timeout=0.3`
