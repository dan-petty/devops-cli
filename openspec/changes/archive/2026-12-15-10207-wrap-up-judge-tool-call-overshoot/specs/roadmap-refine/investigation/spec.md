## ADDED Requirements

### Requirement: A parallel tool batch over the call limit gets one tool-less wrap-up turn
When a model reply in `investigate()` emits more parallel tool calls than remain in `tool_calls_limit` and at least one request remains in the budget, `investigate()` SHALL drop the unexecuted reply, record the `calls` limit hit, and send one wrap-up request with no function tools so the model can return its structured reply. If the wrap-up request still fails to produce a reply, `investigate()` SHALL keep the original `UsageLimitExceeded` stop.

#### Scenario: Parallel overshoot recovers on the wrap-up turn
- **WHEN** 5 tool calls have run out of a `tool_calls_limit` of 10 and the next reply emits 6 parallel tool calls
- **THEN** `investigate()` sends a wrap-up request with no function tools, records `RunLimit.CALLS` on the trace, and returns the structured reply

#### Scenario: Wrap-up refusal keeps the call-limit stop
- **WHEN** the model also calls a tool on the tool-less wrap-up request
- **THEN** `investigate()` stops with `UsageLimitExceeded` and `RunLimit.CALLS`
