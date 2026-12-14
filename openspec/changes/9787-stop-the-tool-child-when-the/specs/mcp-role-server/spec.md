# Spec Delta

## MODIFIED Requirements

### Requirement: A connection shares no state with another connection
A role server SHALL offer no resource, no prompt and no `hydrate_tool_domain`. The tools of a role SHALL not change when a caller hydrates a domain on the stdio server. Each client SHALL have a session of its own, and no tool list or state of one session SHALL reach another.

#### Scenario: Hydration does not leak
- **WHEN** a client hydrates the `docker` domain on the stdio server
- **THEN** the tool list of every role endpoint is the same as before

#### Scenario: Each client has its own session
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_http.py -k own_session` opens a session on `/planning/mcp` and a second client opens a session on the same endpoint
- **THEN** the two sessions have different session ids, and each `tools/list` holds the 25 planning tools

## ADDED Requirements

### Requirement: A role endpoint answers in an event stream
A role endpoint SHALL answer a `tools/list` and a `tools/call` as a `text/event-stream` whose `data:` line holds the JSON-RPC result.

#### Scenario: A tool list and a tool call over an event stream
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_http.py -k event_stream` opens a session on `/planning/mcp` and sends `tools/list` and `tools/call`
- **THEN** each answer is `text/event-stream`, and its `data:` line holds the 25 planning tools and the call result

### Requirement: A role endpoint keeps the cancellation signal
The streamable-http server SHALL build each role app with `json_response=False` and `stateless_http=False`, so the MCP SDK keeps cancellation active for each role.

#### Scenario: The role app options
- **WHEN** `uv run pytest -q tests/ai/mcp/test_remote_server_options.py` replaces `build_role_server` with a fake that records the options of `http_app`, and calls `build_http_app`
- **THEN** the fake records `json_response=False` and `stateless_http=False` for each role
