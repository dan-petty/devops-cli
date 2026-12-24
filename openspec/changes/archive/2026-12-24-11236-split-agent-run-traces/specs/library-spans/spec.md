## MODIFIED Requirements

### Requirement: Agent spans nest under the span open at the run
While telemetry export is on, a pydantic-ai agent run SHALL export an `invoke_agent` span, a `chat` span for each model request with `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` and `gen_ai.usage.cache_read.input_tokens`, and an `execute_tool` span for each tool call. The `invoke_agent` span SHALL nest under the span open at the run, and so SHALL the other spans when the agent has no `StepTraces`. An own span in a tool call SHALL nest under the `execute_tool` span.

#### Scenario: A stage agent with one tool call in a row span
- **WHEN** an agent with no `StepTraces` that calls one tool runs in a `service.job` span
- **THEN** the collector gets one trace with `invoke_agent` under `service.job`, each `chat` span and the `execute_tool` span under `invoke_agent`, and the own span of the tool under `execute_tool`
- **AND** each `chat` span holds its input, output and cache read tokens

## ADDED Requirements

### Requirement: An agent with a tool loop sends its steps in linked traces
The agents of implement, fix-checks and stage, each investigation, the research judge and `devops ai chat` SHALL run their model requests and tool calls in `agent_step` spans outside the trace of the job. A run SHALL start a new trace for every 20 model requests. The root span of each such trace SHALL hold one link to the `invoke_agent` span of the run. A tool call SHALL stay in the trace of the request that asked for it.

#### Scenario: A run of 41 model requests
- **WHEN** an agent with `StepTraces` makes 41 model requests in a `service.job` span
- **THEN** the trace of the job holds only the `service.job` span and the `invoke_agent` span
- **AND** three more traces hold 20, 20 and 1 `chat` spans, and each root is an `agent_step` span with one link to the `invoke_agent` span

#### Scenario: A tool call with an own span
- **WHEN** a tool of an agent with `StepTraces` opens an own span
- **THEN** the own span nests under the `execute_tool` span, which nests under an `agent_step` span of the trace of its `chat` span

#### Scenario: Two runs of one agent
- **WHEN** one agent with `StepTraces` runs two times
- **THEN** each run starts a trace of its own, with a link to its own `invoke_agent` span

#### Scenario: The agents that have it
- **WHEN** the implement agent, the stage agent, an investigation, the research judge and `devops ai chat` each run in a span of their job
- **THEN** no `chat` span has the trace id of that span
