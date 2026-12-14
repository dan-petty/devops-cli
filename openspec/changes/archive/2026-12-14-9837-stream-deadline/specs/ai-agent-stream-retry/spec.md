## ADDED Requirements

### Requirement: A streamed gateway call gives its deadline to each send
A streamed call of a gateway chat model SHALL give no deadline to its caller, because the `FallbackModel` of its sends reads the first event before the caller gets the stream. The call SHALL give its deadline to each send.

#### Scenario: A stream that the agent opens early
- **WHEN** an agent with a `ClearToolResults` capability streams a call of the `devops-coder` gateway group, and the gateway answers with a reply
- **THEN** the run gives the reply after 1 send

## MODIFIED Requirements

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
