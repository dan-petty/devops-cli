# Spec Delta

## MODIFIED Requirements

### Requirement: The implementation role holds no threat-intelligence lookup
The implementation role MUST NOT hold `security_intel_network` or `security_intel_package`, the two tools that send a value the model gives to a threat-intelligence service outside the project.

#### Scenario: The implementation role holds no security lookup
- **WHEN** A test calls `tools_for_role` for the implementation role with the catalogue of the server.
- **THEN** The returned names hold neither `security_intel_network` nor `security_intel_package`.

#### Scenario: The planning and review roles keep the lookups
- **WHEN** A test calls `tools_for_role` for the planning role and for the review role.
- **THEN** Each returned list holds `security_intel_network` and `security_intel_package`.

### Requirement: A connection shares no state with another connection
A role server SHALL offer no resource, no prompt and no `hydrate_tool_domain`. The tools of a role SHALL not change when a caller hydrates a domain on the stdio server. Each client SHALL have a session of its own, and no tool list or state of one session SHALL reach another.

#### Scenario: Hydration does not leak
- **WHEN** a client hydrates the `docker` domain on the stdio server
- **THEN** the tool list of every role endpoint is the same as before

#### Scenario: Each client has its own session
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_http.py -k own_session` opens a session on `/planning/mcp` and a second client opens a session on the same endpoint
- **THEN** the two sessions have different session ids, and each `tools/list` holds the planning tools

### Requirement: The pod stops after the calls in flight
The termination grace of Deployment `mcp-server`, `CONST_MCP_SERVER_STOP_GRACE_SECONDS`, SHALL be longer than its preStop sleep (`CONST_MCP_SERVER_PRESTOP_SLEEP_SECONDS`), the timeout of each tool that a role endpoint serves and the stop of a timed-out child together, so a rollout does not stop a tool call before its timeout. A session lives in the memory of one pod, so a client that holds a session id of an old pod SHALL get HTTP 404 from the new pod and SHALL send `initialize` again.

#### Scenario: The grace outlasts each role tool
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_http.py -k stop_grace` reads the timeout of each tool that a job role holds
- **THEN** `CONST_MCP_SERVER_STOP_GRACE_SECONDS` is longer than the sum of `CONST_MCP_SERVER_PRESTOP_SLEEP_SECONDS`, the longest of those timeouts, `DEFAULT_SHELL_STOP_GRACE_SECONDS` and `DEFAULT_CHILD_STOP_GRACE_SECONDS`.

#### Scenario: A rollout keeps a call in flight
- **WHEN** after the release, an agent records the pod of Deployment `mcp-server`, opens a session on `/planning/mcp` with curl through `kubectl --context "$ctx" -n devops port-forward svc/mcp-server 18001:8001` (an `initialize` request, the `Mcp-Session-Id` header of its answer, and a `notifications/initialized` request), sends a JSON-RPC `tools/call` request for `gh_issue_triage` (about 150 s) with that header, runs `kubectl --context "$ctx" -n devops rollout restart deployment/mcp-server` 20 s later, and then runs `kubectl --context "$ctx" -n devops wait --for=delete pod/<old pod> --timeout=6m`
- **THEN** the response is HTTP 200 with `isError` false in its `text/event-stream` `data:` line, and the wait ends after the response.

#### Scenario: A new pod does not know an old session
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_http.py -k unknown_session` sends `tools/list` with a session id that the app never gave, and then opens a new session with `initialize`
- **THEN** the first request gets HTTP 404, and the new session lists the planning tools.

### Requirement: A role endpoint answers in an event stream
A role endpoint SHALL answer a `tools/list` and a `tools/call` as a `text/event-stream` whose `data:` line holds the JSON-RPC result.

#### Scenario: A tool list and a tool call over an event stream
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_http.py -k event_stream` opens a session on `/planning/mcp` and sends `tools/list` and `tools/call`
- **THEN** each answer is `text/event-stream`, and its `data:` line holds the planning tools and the call result
