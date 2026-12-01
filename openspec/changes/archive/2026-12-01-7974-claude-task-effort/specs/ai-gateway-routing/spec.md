## ADDED Requirements

### Requirement: A request to a Claude group carries the reasoning effort of its task
The CLI SHALL send the setting `reasoning_effort` of the task on every agent request to a Claude group of the gateway, and SHALL send none when the setting is empty. A ladder tier of the implement job SHALL take the settings of the task `implement`.

#### Scenario: A task with an effort
- **WHEN** an agent sends a request to `claude-sonnet-5-5` for a task whose `reasoning_effort` is `high`
- **THEN** the request body holds `reasoning_effort` with the value `high`

#### Scenario: A task with no effort
- **WHEN** an agent sends a request to `claude-sonnet-5-5` and no setting names an effort
- **THEN** the request body holds no `reasoning_effort`

#### Scenario: A ladder tier
- **WHEN** the config sets `ai.tasks.implement.reasoning_effort` to `high` and a step takes a ladder tier of a Claude group
- **THEN** the model of the tier carries the effort `high`
