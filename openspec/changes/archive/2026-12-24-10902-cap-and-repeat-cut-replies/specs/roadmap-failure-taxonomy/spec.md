## ADDED Requirements

### Requirement: A cut structured reply is asked for again
When the output token limit cuts a structured reply, `run_structured_output` SHALL start the run again with the same messages and settings, and log one warning. It SHALL start at most `CONST_AI_OUTPUT_LIMIT_ATTEMPTS` runs, which is 2, and then raise `OutputTokenLimitError`. No other error SHALL start this new run.

#### Scenario: The second reply is complete
- **WHEN** the limit cuts the first reply and the second reply is valid
- **THEN** `run_structured_output` returns the second reply after 2 model calls

#### Scenario: The limit cuts each reply
- **WHEN** the limit cuts the first reply and the second reply
- **THEN** `run_structured_output` raises `OutputTokenLimitError` after 2 model calls

## MODIFIED Requirements

### Requirement: An exception type gives a failure class
The module `failure.py` SHALL hold the tuple `CLASS_BY_EXCEPTION` of (exception type, failure class), most specific first, and `failure_class_of` SHALL return the class of the first entry that the exception matches by `isinstance`. The last entry SHALL be `DevOpsCLIError`. `OutputTokenLimitError`, the error of a structured reply that the output token limit cut, SHALL give `output_cap`, which is not in `INFRA_CLASSES`.

#### Scenario: A mapped exception
- **WHEN** a test gives each mapped exception type to `failure_class_of`
- **THEN** `RoadmapItemChangedError` gives `head_moved`, `StructuredOutputValidationError` gives `parser`, `AIKeySpendLimitError` gives `spend_limit`, `OutputTokenLimitError` gives `output_cap`, `AIClientError` gives `provider`, `RoadmapStageError` gives `plan_defect`, and `GitHubOperationError`, `GitOperationError`, `ToolExecutionError` and `DevOpsCLIError` give `ci_infra`

#### Scenario: A subclass with no entry
- **WHEN** the exception is a subclass of a mapped type that has no entry of its own
- **THEN** the class is the class of its parent

#### Scenario: A reply that the output token limit cut
- **WHEN** the last run of `run_structured_output` gets `OutputTokenLimitExceeded` from pydantic-ai, with or without a `ValidationError` as its cause
- **THEN** it raises `OutputTokenLimitError` with the output token limit of the call and the output tokens of the last reply, `failure_class_of` gives `output_cap`, and `output_cap` is not in `INFRA_CLASSES`
