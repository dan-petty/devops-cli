## MODIFIED Requirements

### Requirement: A request carries the output cap of its model or its task
The CLI SHALL set `max_tokens` on every request to a Claude group of the gateway, to `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS`, a value above the Anthropic default of 4096 output tokens, so that the reply of a stage plan is not cut. A request of a task that sets `ai.tasks.<task>.max_tokens` SHALL carry that value as `max_tokens`. A request of a task that sets none to a model that is not a Claude group SHALL set no `max_tokens`.

#### Scenario: A request to a Claude group
- **WHEN** an agent with a tool output sends a request to `claude-sonnet-5-5` through the gateway
- **THEN** the request body holds an output token limit above 4096

#### Scenario: A request to another model
- **WHEN** an agent sends a request to `devops-chat` or to `deepseek-v4.1-flash-1017` through the gateway
- **THEN** the request body holds the task limit of the task when it sets one, and no output token limit when the task sets none

#### Scenario: A task that sets its own output limit
- **WHEN** a task that sets `ai.tasks.stage.max_tokens` sends a request through the gateway
- **THEN** the request body holds that value as `max_tokens`

## RENAMED Requirements

- FROM: `### Requirement: A request to a Claude group carries an output cap`
- TO: `### Requirement: A request carries the output cap of its model or its task`
