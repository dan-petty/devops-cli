## ADDED Requirements

### Requirement: The pod stops after the calls in flight
The termination grace of Deployment `mcp-server`, `CONST_MCP_SERVER_STOP_GRACE_SECONDS`, SHALL be longer than the timeout of each tool that a role endpoint serves, so a rollout does not stop a tool call before its timeout.

#### Scenario: The grace outlasts each role tool
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_http.py -k stop_grace` reads the timeout of each tool that a job role holds
- **THEN** `CONST_MCP_SERVER_STOP_GRACE_SECONDS` is longer than the longest of those timeouts.

#### Scenario: A rollout keeps a call in flight
- **WHEN** after the release, an agent records the pod of Deployment `mcp-server`, sends a JSON-RPC `tools/call` request for `gh_issue_triage` (about 150 s) to `/planning/mcp` with curl through `kubectl -n devops port-forward svc/mcp-server 18001:8001`, runs `kubectl -n devops rollout restart deployment/mcp-server` 20 s later, and then runs `kubectl -n devops wait --for=delete pod/<old pod> --timeout=6m`
- **THEN** the response is HTTP 200 with `isError` false, and the wait ends after the response.
