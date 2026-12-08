## MODIFIED Requirements

### Requirement: Provider uses retry transport
`create_pydantic_ai_provider` SHALL build the HTTP client of a provider that is not a gateway chat group with the async retry transport and `validate_retryable_status`, so retryable statuses retry at the transport layer while `409` and other non-retryable statuses fail on one send. The HTTP client of a gateway chat group SHALL have no retry transport.

#### Scenario: Provider client transport
- **WHEN** the provider builds its async client for `openai` with no gateway caller
- **THEN** the client transport is the async retry transport with `validate_retryable_status` and `max_retries=0` on the resolved direct model

#### Scenario: Direct provider retries once per transport attempt and never stacks SDK retries
- **WHEN** an `openai` or `anthropic` direct model sees connect failures, a `503` then `200`, or a `409` conflict under `clock`
- **THEN** connect exhaustion sends 3 times (not 9), `503` then `200` recovers with `clock.waits == [1.0]`, and `409` fails after 1 send

#### Scenario: Gateway client transport
- **WHEN** the provider builds its async client for `openai` with `gateway_caller`, and for `system-one` with `gateway_caller`
- **THEN** the transport of the `openai` client is not the async retry transport, and the transport of the `system-one` client is

## ADDED Requirements

### Requirement: Async clock seam and typed stream-cut retry
Async retry sleeps in `ai/retries`, `ai/providers`, and `roadmap/mcp` SHALL call `devops_cli.core.clock.sleep_async`, which SHALL raise an audit event enforced by the test real-sleep budget. Mid-stream cuts SHALL raise `StreamCutError` (`AIClientError` subclass) so `is_pre_chunk_reset` matches by exception type rather than message text.

#### Scenario: Async waits record on the fake clock
- **WHEN** `create_async_retry_transport`, `jev_retry_transport`, or `RoadmapMcpToolset` retries an async failure under `clock`
- **THEN** waits advance `clock.waits` without blocking in real time

#### Scenario: Zero-chunk Ollama stream cut retries via StreamCutError
- **WHEN** an Ollama stream raises `StreamCutError` before yielding any chunk
- **THEN** `is_pre_chunk_reset` matches `StreamCutError` and the stream retries
