# Spec Delta

## ADDED Requirements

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
