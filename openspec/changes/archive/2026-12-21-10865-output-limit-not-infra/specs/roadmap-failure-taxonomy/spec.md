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
- **WHEN** `run_structured_output` gets `OutputTokenLimitExceeded` from pydantic-ai, with or without a `ValidationError` as its cause
- **THEN** it raises `OutputTokenLimitError` with the output token limit of the call and the output tokens of the last reply, `failure_class_of` gives `output_cap`, and `output_cap` is not in `INFRA_CLASSES`

### Requirement: A failure class has a wait
The module `failure.py` SHALL hold the read-only mapping `RETRY_AFTER` from each class that `CLASS_BY_EXCEPTION` gives to a `timedelta`: `provider` 1 hour, `parser` 6 hours, `plan_defect` 1 hour, `ci_infra` 1 hour, `head_moved` 0, `plan_unreadable` 6 hours, `spend_limit` 1 hour and `output_cap` 6 hours. The keys of `RETRY_AFTER` SHALL be exactly the classes of `CLASS_BY_EXCEPTION`, and no value SHALL be `None`.

#### Scenario: The keys
- **WHEN** a test reads the keys of `RETRY_AFTER` and the classes of `CLASS_BY_EXCEPTION`
- **THEN** the two sets are equal

#### Scenario: The waits
- **WHEN** a test reads the value of each key
- **THEN** it finds 1 hour for `provider`, `plan_defect`, `ci_infra` and `spend_limit`, 6 hours for `parser`, `output_cap` and `plan_unreadable`, and 0 for `head_moved`
