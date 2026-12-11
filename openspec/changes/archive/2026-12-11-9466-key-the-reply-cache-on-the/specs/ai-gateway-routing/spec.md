## MODIFIED Requirements

### Requirement: A request to a gateway chat model sends the reasoning effort of its task
The CLI SHALL send the setting `reasoning_effort` of the task on every request to a chat model of the gateway, from a structured call and from an agent run, and SHALL send no `reasoning_effort` field when neither the task nor `ai.reasoning_effort` names an effort. A task effort SHALL win over `ai.reasoning_effort`. The CLI MUST NOT set the effort on a model of a direct provider or on a decision model of the gateway.

#### Scenario: A task with an effort
- **WHEN** an agent sends a request to `claude-sonnet-5-5` of the gateway for a task whose `reasoning_effort` is `high`
- **THEN** the request body holds `reasoning_effort` with the value `high`

#### Scenario: A task with no effort
- **WHEN** an agent sends a request to `claude-sonnet-5-5` and no setting names an effort, and when a `chat_structured` call and a `build_agent` run of the task `refine` reach the gateway stub with no `reasoning_effort` under `ai.tasks.refine` and none under `ai`
- **THEN** each request body holds no `reasoning_effort` key

#### Scenario: A structured call of a task with an effort
- **WHEN** a `chat_structured` call runs for the task `refine` with `ai.tasks.refine.reasoning_effort` set to `low`, against a gateway stub that records the request body
- **THEN** the recorded request body holds `"reasoning_effort": "low"`

#### Scenario: An agent run of a task with an effort
- **WHEN** a `build_agent(task="refine")` run reaches the gateway stub with `ai.tasks.refine.reasoning_effort` set to `low`
- **THEN** the recorded request body holds `"reasoning_effort": "low"`

#### Scenario: The task effort wins over the global effort
- **WHEN** a request of the task `refine` reaches the gateway stub with `ai.reasoning_effort` set to `high` and `ai.tasks.refine.reasoning_effort` set to `low`
- **THEN** the recorded request body holds `"reasoning_effort": "low"`

#### Scenario: A model of a direct provider
- **WHEN** `anthropic:claude-sonnet-5-5` is resolved with provider `anthropic` and a task `reasoning_effort` of `high`
- **THEN** the model settings hold no `openai_reasoning_effort` key

#### Scenario: A decision model of the gateway
- **WHEN** `ai.tasks.refine.model` is `typesafe/jev-1.14` on provider `gateway` with `ai.tasks.refine.reasoning_effort` set to `high`, and a `build_agent(task="refine")` run and two `client.chat` calls of the task, one with no effort and one with `high`, reach the gateway stub
- **THEN** no recorded request body holds a `reasoning_effort` key, and only the first `client.chat` call reaches the stub
