# library-spans Specification

## Purpose
The spans that pydantic-ai, the MCP client and the LLM gateway client make through the OpenTelemetry API: how they nest under the own spans of devops-cli, what text they hold, how they reach the collector, and which host gets their trace context.

## Requirements

### Requirement: Agent spans nest under the span open at the run
While telemetry export is on, a pydantic-ai agent run SHALL export an `invoke_agent` span, a `chat` span for each model request with `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` and `gen_ai.usage.cache_read.input_tokens`, and an `execute_tool` span for each tool call. The `invoke_agent` span SHALL nest under the span open at the run, and so SHALL the other spans when the agent has no `StepTraces`. An own span in a tool call SHALL nest under the `execute_tool` span.

#### Scenario: A stage agent with one tool call in a row span
- **WHEN** an agent with no `StepTraces` that calls one tool runs in a `service.job` span
- **THEN** the collector gets one trace with `invoke_agent` under `service.job`, each `chat` span and the `execute_tool` span under `invoke_agent`, and the own span of the tool under `execute_tool`
- **AND** each `chat` span holds its input, output and cache read tokens

### Requirement: Library spans hold no prompt or tool text by default
While `telemetry.capture_llm_content` is false, which is the default, the pydantic-ai spans SHALL hold no text of a prompt, a reply, a tool argument or a tool result.

#### Scenario: An agent run with content capture off
- **WHEN** an agent runs with a prompt and a tool reply that each hold a marker phrase
- **THEN** no attribute of an exported span holds either marker phrase

### Requirement: Library spans go through the exporter of the tracer
Library spans SHALL go to the collector through the exporter of the process's tracer, as OTLP protobuf in batches. In a dry run, no library span SHALL be sent. The process SHALL set no `OTEL_EXPORTER_OTLP_ENDPOINT` and use no stock OTLP exporter for them.

#### Scenario: An agent run in a dry run
- **WHEN** an agent runs in a row span during a dry run
- **THEN** the collector gets no export request

#### Scenario: A protobuf trace request
- **WHEN** the exporter sends a protobuf trace request
- **THEN** the collector gets the span it encodes, on the path of the trace signal

### Requirement: Trace context goes to the gateway only
The requests of the LLM gateway client SHALL carry the `traceparent` of their HTTP client span. The global propagator of the OpenTelemetry API SHALL inject nothing, so no other request, an MCP request included, SHALL get a `traceparent` or `baggage` from the library span instrumentation.

#### Scenario: A gateway call and a call to another host
- **WHEN** an agent calls the gateway and then the same span sends a request to another host
- **THEN** the gateway request carries the `traceparent` of its `POST` span, and the other request carries none

#### Scenario: An MCP tool call in a row span
- **WHEN** an agent calls a tool of a roadmap MCP server in a row span that holds baggage
- **THEN** the `_meta` of the tool request holds no `traceparent`, `tracestate` or `baggage`

### Requirement: The Logfire bridge exports through the exporter of the tracer
When the `--logfire` option of a review command turns on the Logfire bridge, Logfire SHALL own the agent spans, and the bridge SHALL hand its spans to the collector through the exporter of the tracer. The bridge SHALL send nothing to Logfire's cloud and pass no token. While an `OTEL_EXPORTER_OTLP_*ENDPOINT` variable is set, the bridge SHALL NOT configure Logfire, because Logfire then adds a stock OTLP exporter.

#### Scenario: A span of the Logfire bridge
- **WHEN** the Logfire bridge is on and an agent span ends under a row span
- **THEN** the collector gets the agent span under the row span
- **AND** the library span setup sets no provider of its own

#### Scenario: A Logfire token is set
- **WHEN** `LOGFIRE_TOKEN` is set and the bridge starts
- **THEN** the bridge configures Logfire with `send_to_logfire=False` and no token

#### Scenario: An OTLP endpoint variable is set
- **WHEN** `OTEL_EXPORTER_OTLP_ENDPOINT` or a signal endpoint variable is set and the bridge starts
- **THEN** the bridge stops with `LogfireConfigurationError`, which names the variable, and does not configure Logfire

### Requirement: The MCP server installs the SDK provider before its transport
`devops mcp serve` SHALL install the process's OpenTelemetry SDK tracer provider before it starts the stdio, sse or streamable-http transport, so a FastMCP span is recorded rather than dropped.

#### Scenario: The install precedes the stdio transport
- **WHEN** a test replaces the provider install and the stdio transport with fakes and starts the server
- **THEN** the install runs one time and before the transport

### Requirement: A tool call exports a tool span
While telemetry export is on, a tool call through the MCP server SHALL export a span named `tools/call <tool>` to the collector.

#### Scenario: One tool call exports one tool span
- **WHEN** a client calls one tool through the in-memory MCP server with telemetry export on
- **THEN** the collector holds a span named `tools/call <tool>` for that tool

### Requirement: An agent run names its span after the agent

Every pydantic-ai `Agent` that devops-cli builds SHALL have a name, so its run span is `invoke_agent <name>`. `build_agent` SHALL require the `name` keyword argument and SHALL pass it to the `Agent`.

#### Scenario: A named agent in a row span

- **WHEN** a test builds an agent with `name="stage"` and runs it in a `service.job` span
- **THEN** the collector holds a span named `invoke_agent stage` under the span `service.job`

#### Scenario: A build with no name

- **WHEN** a test calls `build_agent` with no `name` argument
- **THEN** the call raises `TypeError`, and `uv run mypy src/devops_cli` reports each call site that omits the name

### Requirement: Each agent of the source has a fixed name

Each `investigate` call in `src/devops_cli` SHALL pass a string literal `name`, and so SHALL each `build_agent` call and each of the three `Agent(...)` calls that `build_agent` does not make, except the `build_agent` call of `investigate`, which SHALL pass its own `name` argument. The refine judge and the refine investigation SHALL pass different names.

#### Scenario: A census of the agent calls of the source

- **WHEN** a test parses each `build_agent` call and each `investigate` call in `src/devops_cli`, and the `Agent(...)` calls of `stage_agent.py`, `phases/agent.py` and `phases/rebase.py`
- **THEN** every call passes `name`, each value is a string literal, and the value of the `build_agent` call in `refine_investigation.py` is the `name` argument of `investigate`

#### Scenario: The judge and the investigation keep separate names

- **WHEN** a test reads the `investigate(...)` call of `src/devops_cli/roadmap/refine/refine_judge.py` and the call of `src/devops_cli/roadmap/refine/refine.py`
- **THEN** the judge passes `name="refine_judge"` and the investigation passes `name="refine_investigation"`

#### Scenario: The investigation gives the name to the agent

- **WHEN** a test replaces `build_agent` in `src/devops_cli/roadmap/refine/refine_investigation.py` with a recorder and calls `investigate(..., name="refine_judge")`
- **THEN** the recorded `build_agent` call has `name="refine_judge"`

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
