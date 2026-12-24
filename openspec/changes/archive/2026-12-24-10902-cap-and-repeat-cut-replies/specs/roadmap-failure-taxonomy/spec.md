## ADDED Requirements

### Requirement: A cut reply is asked for again
When the output token limit cuts a reply in a run of `run_structured_output` or `investigate`, streamed or not, the capability `CutReplyRetry` SHALL send the same request again. It SHALL take at most `CONST_AI_OUTPUT_LIMIT_ATTEMPTS` cut replies for each step, which is 2, and SHALL keep the messages and tool results of the run. A reply that holds a complete JSON object, or tool calls that all have complete arguments, SHALL stay.

#### Scenario: The second reply is complete
- **WHEN** the limit cuts the first reply and the second reply is valid
- **THEN** the run returns the second reply after 2 model requests

#### Scenario: A complete reply ends at the limit
- **WHEN** the first reply holds a valid answer and has the finish reason `length`
- **THEN** the run returns that reply after 1 model request

### Requirement: A cut reply has a record and an error class
Each cut reply SHALL write its own spend record. When the limit cuts the last reply, `run_structured_output` and the refine judge SHALL raise `OutputTokenLimitError`.

#### Scenario: The ledger holds each reply
- **WHEN** the limit cuts the first reply and the second reply is valid
- **THEN** the spend ledger holds 2 records, each with the tokens and the seconds of its own request

#### Scenario: The limit cuts each reply
- **WHEN** the limit cuts the first reply and the second reply
- **THEN** `run_structured_output` raises `OutputTokenLimitError` after 2 model requests

#### Scenario: The limit cuts each reply of the refine judge
- **WHEN** the limit cuts the two replies of the refine judge
- **THEN** the judge raises `OutputTokenLimitError` with the step `judge`, and the class of the result line is `output_cap`
