## ADDED Requirements

### Requirement: A request to a Claude group sends the reasoning effort of its task
The CLI SHALL send the setting `reasoning_effort` of the task on every agent request to a Claude group of the gateway, and SHALL send none when the setting is empty.

#### Scenario: A task with an effort
- **WHEN** an agent sends a request to `claude-sonnet-5-5` for a task whose `reasoning_effort` is `high`
- **THEN** the request body holds `reasoning_effort` with the value `high`

#### Scenario: A task with no effort
- **WHEN** an agent sends a request to `claude-sonnet-5-5` and no setting names an effort
- **THEN** the request body holds no `reasoning_effort`

## REMOVED Requirements

### Requirement: A request to a Claude group carries the reasoning effort of its task
**Reason**: The requirement `A request to a Claude group sends the reasoning effort of its task` replaces it (#8040).
**Migration**: None.
