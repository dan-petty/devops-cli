# roadmap-mcp-client Specification

## Purpose
Client integration connecting roadmap stage and implement jobs to role-scoped remote MCP tools over streamable HTTP.

## Requirements

### Requirement: Remote tools join the toolset
When a job opens the MCP client with the remote URL, the job MUST add its role's remote tools through the pydantic-ai MCP client.

#### Scenario: A job with the MCP client
- **WHEN** a job opens the MCP client with the URL and the fake MCP server offers a tool.
- **THEN** The agent of the job can call that remote tool beside its local tools.

### Requirement: Local tools win
A local tool MUST win when a remote tool has the same name.

#### Scenario: Remote name clash
- **WHEN** The fake MCP server offers a tool with the name of a local tool.
- **THEN** The agent calls the local tool and the remote tool is not added under that name.

### Requirement: Remote call bounds
Each remote MCP call MUST use `roadmap.mcp.timeout_seconds` and MUST count in the job's tool-call limit.

#### Scenario: Remote call exceeds timeout
- **WHEN** A fake remote tool sleeps past that timeout.
- **THEN** The call fails as a tool error and the run trace records the timeout.

### Requirement: Remote call trace
The run trace MUST record each remote MCP call, its result and its timeout.

#### Scenario: Trace after a remote call
- **WHEN** A job with the MCP client makes one remote call.
- **THEN** The `RunTrace` holds one entry for that remote call.

### Requirement: Remote failure is a tool error
A failure of a remote MCP call MUST reach the model as a tool error and MUST NOT stop the job.

#### Scenario: Remote tool fails
- **WHEN** The fake MCP server returns an error for a remote tool call.
- **THEN** The model receives the error text and the job continues.

### Requirement: Server down at start
When the MCP server is unavailable at job start, the job MUST stop with a class that names the MCP server.

#### Scenario: Server unavailable at start
- **WHEN** The fake MCP server refuses the first connection.
- **THEN** The job raises `RoadmapMcpUnavailableError` with the server URL.

### Requirement: Credential and role
The job MUST send the MCP bearer token for its role.

#### Scenario: A job authenticates
- **WHEN** A job with the stage role connects to the fake MCP server.
- **THEN** The fake server receives `mcp.stage_token` and grants the stage role.

### Requirement: Offline tests
The tests MUST use an in-process fake MCP server and MUST make no network request.

#### Scenario: Offline test run
- **WHEN** The roadmap MCP tests run with no network.
- **THEN** The fake server answers every MCP call and no socket opens.

### Requirement: First connection retry
`RoadmapMcpToolset.__aenter__` SHALL retry a refused first connection until it succeeds or `ROADMAP_MCP_CONNECT_RETRY_SECONDS` expires, with exponential delays from `ROADMAP_MCP_CONNECT_RETRY_INITIAL_SECONDS` capped at `ROADMAP_MCP_CONNECT_RETRY_MAX_SECONDS`. When the budget expires, it SHALL raise `RoadmapMcpUnavailableError` with the target URL and the last connection error as its cause. It SHALL NOT retry an authentication failure.

#### Scenario: A refused attempt then a success
- **WHEN** the first two attempts raise `ConnectionRefusedError` and the third succeeds
- **THEN** `__aenter__` returns the toolset and no `RoadmapMcpUnavailableError` is raised

#### Scenario: Every attempt is refused
- **WHEN** every attempt within the budget raises `ConnectionRefusedError`
- **THEN** `RoadmapMcpUnavailableError` names the target URL and its cause is the last `ConnectionRefusedError`

#### Scenario: An authentication failure
- **WHEN** the first attempt raises an authentication error
- **THEN** the client makes one attempt and raises `RoadmapMcpUnavailableError`

#### Scenario: The budget comes from constants
- **WHEN** the retry runs
- **THEN** the total budget is `ROADMAP_MCP_CONNECT_RETRY_SECONDS` from `src/devops_cli/config/constants.py`, and the initial and maximum delays are its two companions

### Requirement: Reinitialize after a lost session
When a remote MCP call fails with the MCP SDK `"Session terminated"` error (HTTP 404 for a stale session ID), `RoadmapMcpToolset.call_tool` SHALL log one warning naming the lost session, open a new MCP session with no session ID, and repeat the call at most once per `call_tool` invocation, all within the original `roadmap.mcp.timeout_seconds` bound. It SHALL NOT open a new session for any other error.

#### Scenario: The server answers 404 for the session id
- **WHEN** the fake MCP server answers HTTP 404 for the first session ID
- **THEN** the toolset logs one warning naming the lost session, sends a second `initialize` with no session ID, and returns the result of the repeated call on the new session

#### Scenario: The new session is lost too
- **WHEN** the fake MCP server answers HTTP 404 for the second session ID as well
- **THEN** the call returns one tool error and sends no third `initialize`

#### Scenario: The server answers 500
- **WHEN** the fake MCP server answers HTTP 500 for a call
- **THEN** the call returns one tool error and sends no second `initialize`

#### Scenario: The new session handshake exceeds the timeout
- **WHEN** the fake MCP server delays the second `initialize` past `roadmap.mcp.timeout_seconds`
- **THEN** the call returns the timeout tool error and sends no repeated call
