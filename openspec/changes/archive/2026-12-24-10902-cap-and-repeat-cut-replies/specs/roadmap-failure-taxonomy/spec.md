## ADDED Requirements

### Requirement: A cut reply is asked for again
When the output token limit cuts the reply of a model request of `run_structured_output` or of `investigate`, streamed or not, the capability `CutReplyRetry` SHALL send the same request again. It SHALL make at most `CONST_AI_OUTPUT_LIMIT_ATTEMPTS` attempts, which is 2, and SHALL keep the messages and the tool results of the run. Each attempt SHALL write its own spend record. When the limit cuts the last attempt, `run_structured_output` and the refine judge SHALL raise `OutputTokenLimitError`.

#### Scenario: The second reply is complete
- **WHEN** the limit cuts the first reply and the second reply is valid
- **THEN** the run returns the second reply after 2 model requests, and the spend ledger holds 2 records

#### Scenario: The limit cuts each reply
- **WHEN** the limit cuts the first reply and the second reply
- **THEN** `run_structured_output` raises `OutputTokenLimitError` after 2 model requests

#### Scenario: The limit cuts each reply of the refine judge
- **WHEN** the limit cuts the two replies of the refine judge
- **THEN** the judge raises `OutputTokenLimitError` with the step `judge`, and the class of the result line is `output_cap`
