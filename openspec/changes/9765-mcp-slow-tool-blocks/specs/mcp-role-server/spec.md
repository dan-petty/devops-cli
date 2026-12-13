## ADDED Requirements

### Requirement: The pod stops after the calls in flight
The termination grace of Deployment `mcp-server`, `CONST_MCP_SERVER_STOP_GRACE_SECONDS`, SHALL be longer than the timeout of each tool that a role endpoint serves, so a rollout does not stop a tool call before its timeout.

#### Scenario: The grace outlasts each role tool
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_http.py -k stop_grace` reads the timeout of each tool that a job role holds
- **THEN** `CONST_MCP_SERVER_STOP_GRACE_SECONDS` is longer than the longest of those timeouts.

#### Scenario: A rollout keeps a call in flight
- **WHEN** an agent starts a `gh_issue_view` call on `/planning/mcp` and restarts Deployment `mcp-server` while the call runs
- **THEN** the call returns the issue, and no client gets `RemoteProtocolError`.
