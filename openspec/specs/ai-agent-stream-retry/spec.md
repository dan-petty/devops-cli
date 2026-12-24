# ai-agent-stream-retry Specification

## Purpose
This specification defines retry behavior for asynchronous Pydantic AI agent requests and streams to handle transient network errors safely without duplicating stream output.

## Requirements

### Requirement: Async retry before first chunk
The pydantic-ai model of a gateway chat group SHALL send a call again when the call never reached the gateway (a `ModelConnectionError` with the phase `connect` or `pool`), or when its stream failed before its first event: an error frame in the stream, a stream that broke, or a stream with no content. A first chunk with only the role is no event.

#### Scenario: Reset before first chunk
- **WHEN** a fake gateway answers the first streamed call with status 200, a keepalive comment and the end of the connection, and answers the second call with a reply
- **THEN** the agent run returns the reply of the second call, and the gateway got 2 calls

#### Scenario: An error frame before the first event
- **WHEN** a fake gateway answers the first streamed call with status 200 and an error frame with code 408, or with a first chunk that holds only the role and then that error frame, and answers the second call with a reply
- **THEN** the agent run returns the reply of the second call, and the gateway got 2 calls

#### Scenario: A connect that fails
- **WHEN** the connect of the first call fails and the second call gets a reply
- **THEN** the agent run returns the reply, and the transport saw 2 calls

### Requirement: No replay after output
The pydantic-ai model of a gateway chat group MUST NOT send a call again after its stream emitted its first event. The failure SHALL end the call once.

#### Scenario: Reset after first chunk
- **WHEN** a fake gateway answers a streamed call with status 200, one chunk of text and then the end of the connection
- **THEN** the agent run raises `ModelConnectionError` with the phase `read`, and the gateway got 1 call

#### Scenario: An error frame after the first event
- **WHEN** a fake gateway answers a streamed call with status 200, one chunk of text and then an error frame with code 408
- **THEN** the agent run raises `ModelHTTPError` with `in_stream` set, and the gateway got 1 call

### Requirement: Bounded retry attempts
The pydantic-ai model of a gateway chat group SHALL send a call that did not reach the gateway, or whose stream failed before its first event, at most `ai.max_retries` + 1 times, with no wait between the sends. When each send fails, it SHALL raise the error of the last send, not a `FallbackExceptionGroup`. The OpenAI SDK under it SHALL make no retry of its own.

#### Scenario: Retry limit reached
- **WHEN** `ai.max_retries` is 2 and each connect fails
- **THEN** the transport saw 3 calls, and the run raises `ModelConnectionError` with the phase `connect`

#### Scenario: Each stream fails before its first event
- **WHEN** `ai.max_retries` is 1 and the fake gateway answers each streamed call with status 200 and an error frame with code 408
- **THEN** the gateway got 2 calls, and the run raises `ModelHTTPError` with status 408

### Requirement: Non-retryable failures
The pydantic-ai model of a gateway chat group MUST NOT send a call again when the gateway answered it with an HTTP status other than 429, because the gateway retried it already. A `retry-after` header SHALL NOT change this.

#### Scenario: The gateway answers 503
- **WHEN** `ai.max_retries` is 3 and the fake gateway answers a streamed call with status 503 or 500 and `retry-after: 1`
- **THEN** the gateway got 1 call, and the run raises `ModelHTTPError` with that status

#### Scenario: A spent budget
- **WHEN** the fake gateway answers a call with status 422, which LiteLLM sends for a spent budget
- **THEN** the gateway got 1 call, and the run raises `ModelHTTPError` with status 422

#### Scenario: Authentication failure
- **WHEN** the fake gateway answers a call with status 401
- **THEN** the gateway got 1 call, and the run raises `ModelHTTPError` with status 401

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

### Requirement: GitHub session unchanged
The GitHub session MUST keep its own retry rules and MUST NOT opt in to the new retry policy.

#### Scenario: GitHub session client
- **WHEN** the GitHub session builds its async client
- **THEN** the client has no retry transport from this change.

### Requirement: One deadline over all sends of a gateway call
The pydantic-ai model of a gateway chat group SHALL set the model setting `request_timeout` to `ai.request_timeout_seconds` unless the run sets one. The deadline SHALL start once for a call and SHALL cover every send of it and the read of its stream. A call past the deadline SHALL raise `ModelRequestTimeout` and SHALL get no further send. This SHALL also apply when the agent opens the stream before it gives the stream to the run.

#### Scenario: The default deadline
- **WHEN** a gateway chat model is resolved with `ai.request_timeout_seconds` 300
- **THEN** its settings hold `request_timeout` 300 and `max_retries` 0

#### Scenario: A second send that answers after the deadline of the call
- **WHEN** `request_timeout` is 0.5 s, the first send fails before its first event after 0.4 s, and the second send answers 0.3 s after it starts, with and without a `ClearToolResults` capability on the agent
- **THEN** the run raises `ModelRequestTimeout` with the timeout 0.5 s, after 2 sends

#### Scenario: A stream that stops after its first event
- **WHEN** `request_timeout` is 0.3 s, and the gateway sends a first content event and then nothing for 5 s, with and without a `ClearToolResults` capability on the agent
- **THEN** the run raises `ModelRequestTimeout` with the setting `request_timeout` and the timeout 0.3 s, after 1 send

### Requirement: Async clock seam and typed stream-cut retry
Async retry sleeps in `ai/retries`, `ai/providers`, and `roadmap/mcp` SHALL call `devops_cli.core.clock.sleep_async`, which SHALL raise an audit event enforced by the test real-sleep budget. Mid-stream cuts SHALL raise `StreamCutError` (`AIClientError` subclass) so `is_pre_chunk_reset` matches by exception type rather than message text.

#### Scenario: Async waits record on the fake clock
- **WHEN** `create_async_retry_transport`, `jev_retry_transport`, or `RoadmapMcpToolset` retries an async failure under `clock`
- **THEN** waits advance `clock.waits` without blocking in real time

#### Scenario: Zero-chunk Ollama stream cut retries via StreamCutError
- **WHEN** an Ollama stream raises `StreamCutError` before yielding any chunk
- **THEN** `is_pre_chunk_reset` matches `StreamCutError` and the stream retries

### Requirement: A streamed gateway call gives its deadline to each send
A streamed call of a gateway chat model SHALL give no deadline to its caller, because the `FallbackModel` of its sends reads the first event before the caller gets the stream. The call SHALL give its deadline to each send.

#### Scenario: A stream that the agent opens early
- **WHEN** an agent with a `ClearToolResults` capability streams a call of the `devops-coder` gateway group, and the gateway answers with a reply
- **THEN** the run gives the reply after 1 send

### Requirement: GatewayCallModel enforces request_timeout inside a FallbackModel cascade
`GatewayCallModel.request_stream` SHALL merge its own model settings with caller `model_settings` before starting deadlines and delegating to inner sends so that a stalled stream on a member of an outer `FallbackModel` raises `ModelRequestTimeout` at its `request_timeout`.

#### Scenario: Cascade member stalls after its first event
- **WHEN** an outer `FallbackModel` wraps two `GatewayCallModel` instances with `request_timeout=0.3` and the first member stalls after yielding its first SSE event
- **THEN** the streamed agent run raises `ModelRequestTimeout` with `setting="request_timeout"` and `timeout=0.3`

### Requirement: A call over the request limit waits and goes again
When the gateway answers a model call of an agent run with HTTP 429, the capability `RateLimitWait` SHALL wait for `retry-after` and SHALL send the same call again, streamed or not. With no `retry-after`, it SHALL wait for 1 to 2 windows of `CONST_AI_RATE_LIMIT_WINDOW_SECONDS`, which is 60 s. Each wait SHALL write one line to the log with its seconds.

#### Scenario: The limit resets
- **WHEN** a fake gateway answers a streamed or a whole call with HTTP 429 and `retry-after: 60` two times, and then with a reply
- **THEN** the run returns the reply after 3 calls and 2 waits of 60 s, and the log holds one line for each wait

#### Scenario: An answer with no header
- **WHEN** the fake gateway answers the first call with HTTP 429 and no `retry-after`, and the second call with a reply
- **THEN** the run returns the reply after 1 wait of 60 s to 120 s

#### Scenario: The work of the run stays
- **WHEN** the gateway answers the call after a tool call of the implement agent or of the stage agent with HTTP 429 and `retry-after: 60`
- **THEN** the run waits, sends the call again with the result of the tool, and ends with the reply

### Requirement: The wait for the request limit has a limit
`RateLimitWait` SHALL make at most `CONST_AI_RATE_LIMIT_ATTEMPTS` sends of one call, which is 5, and the count SHALL NOT depend on `ai.max_retries`. When the wait is longer than 2 windows, or ends after the deadline of the call, the run SHALL raise the HTTP 429 with no wait. An error frame with code 429 in an open stream SHALL keep the rule of each other frame. When the caller of `chat_structured` gives `timeout`, that time SHALL be the deadline of each model request, so no wait ends after it.

#### Scenario: The limit does not reset
- **WHEN** the fake gateway answers each call with HTTP 429 and `retry-after: 60`
- **THEN** the run raises `ModelRateLimitError` after 5 calls and 4 waits

#### Scenario: A wait that does not fit
- **WHEN** `retry-after` is 60 and the deadline of the call is 30 s, or `retry-after` is 3600
- **THEN** the run raises `ModelRateLimitError` after 1 call and no wait

#### Scenario: An error frame in an open stream
- **WHEN** `ai.max_retries` is 1 and the fake gateway answers each streamed call with status 200 and an error frame with code 429
- **THEN** the gateway got 2 calls with no wait between them, and the run raises `ModelHTTPError`

#### Scenario: A proposal of intake under a lasting limit
- **WHEN** the gateway answers each call of `GatewayIntakeModel.propose` with HTTP 429 and `retry-after: 60`, with the default limits of `roadmap.intake`
- **THEN** the gateway got 2 calls, the proposal ends inside `total_timeout_s`, and its error names `propose` and HTTP 429

#### Scenario: A judge call near the end of the consolidate run
- **WHEN** 61 s are left before the deadline of the run, and the gateway answers each call with HTTP 429 and `retry-after: 60`
- **THEN** the gateway got 1 call, and the judge raises `ModelGatewayUnreachableError` before the deadline
