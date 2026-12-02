## MODIFIED Requirements

### Requirement: A reply cut by the output token limit names the limit
A plan run or a review run of the stage job whose last model reply ends with the finish reason `length` SHALL fail with a `RoadmapStageError` that names the output token limit that applied to its request and the setting that raises that limit. The failure SHALL NOT be a schema failure, and the record of the failed item SHALL NOT show a count of schema violations for it.

#### Scenario: A plan reply cut by the limit
- **WHEN** the model of a plan run answers with the finish reason `length` and no part
- **THEN** the run raises a `RoadmapStageError` whose message names the output token limit and `max_tokens`, and the error is not a `StructuredOutputValidationError`

#### Scenario: A review reply cut by the limit
- **WHEN** the model of a review run answers with the finish reason `length` and no part
- **THEN** the run raises the same error

#### Scenario: A stop that the limit did not cause
- **WHEN** a run ends because the reply broke the schema, or because a budget limit was spent
- **THEN** the stop is not marked as a stop by the output token limit

#### Scenario: A task outside the Claude group sets no task limit
- **WHEN** a stage plan run of a task outside the Claude group ends with the finish reason `length`, and the task sets no max_tokens
- **THEN** the failure message names the model that ran, states that the request carried no output limit so the provider default applied, names the setting `ai.tasks.stage.max_tokens` as the one that sets a limit, holds the finish reason `length` and the output token count of the cut reply, and holds no `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS`

#### Scenario: A task whose request carried its own limit
- **WHEN** a stage plan run of a task that sets `ai.tasks.stage.max_tokens` ends with the finish reason `length`
- **THEN** the failure message names the setting `ai.tasks.stage.max_tokens` and the value of that limit

#### Scenario: A Claude group stage task at 32000
- **WHEN** a stage plan run of a task in the Claude group of the gateway ends with the finish reason `length` at 32000 output tokens
- **THEN** the failure message names `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS` and 32000
