## MODIFIED Requirements

### Requirement: The review runs with a budget of its own
The review SHALL run through `investigate()` with the limits `CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS` and `CONST_ROADMAP_REFINE_JUDGE_MAX_TOOL_CALLS`, count each tool call for the toolset `judge` of the row `refine`, and keep the spend type `judge` and the stage `refine`. A review that stops with no reply SHALL log a `refine_judge` error result line and SHALL raise a typed `AIClientError` with step `judge`, so it approves no item.

#### Scenario: Tool calls without end
- **WHEN** the model answers each request of the review with a tool call
- **THEN** the review stops within `CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS` requests, logs a `refine_judge` line with `result=error` and `class=limit_reached`, and raises `AgentLimitReachedError` (a subclass of `AIClientError`) with step `judge`

#### Scenario: Output retries run out
- **WHEN** the review stops because its reply fails output validation past `output_retries`
- **THEN** the review logs a `refine_judge` line with `result=error` and `class=parser` and raises `StructuredOutputValidationError` with step `judge`

#### Scenario: A review with 2 tool calls
- **WHEN** the review makes 2 tool calls and gives a verdict
- **THEN** the result line `refine_judge` has `tool_calls=2`, and the counter `devops_cli_roadmap_tool_calls_total` counts each call with the toolset `judge`
