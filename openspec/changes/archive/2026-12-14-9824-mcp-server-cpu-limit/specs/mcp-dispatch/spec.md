## MODIFIED Requirements

### Requirement: The HTTP server runs two commands at the same time
`devops mcp serve --transport streamable-http` SHALL run its tools on a dispatcher with `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS` slots, and that value SHALL be 2, so one slow call does not hold back the calls of other clients. The stdio server SHALL keep `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` slots. The container of Deployment `mcp-server` SHALL have a CPU limit of one core for each slot, so two children that start at once are not throttled.

#### Scenario: Each server has its own slots
- **WHEN** `uv run pytest -q tests/commands/test_mcp_serve.py tests/commands/test_mcp_serve_stdio_and_sse.py -k own_slots` runs `devops mcp serve` with a stub start of FastMCP, and with `--transport streamable-http` and the `server_starter` fixture
- **THEN** the stdio server serves on `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` slots, and the streamable-http server on `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS` slots.

#### Scenario: Two calls run at the same time
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_dispatcher.py -k same_time` dispatches two commands on a dispatcher with `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS` slots, and the children wait on one barrier for two parties
- **THEN** both calls return their output, and the barrier does not break.

#### Scenario: Two calls next to each other
- **WHEN** after the release, an agent sends a JSON-RPC `tools/call` request for `gh_issue_view` to `/planning/mcp` with curl through `kubectl --context "$ctx" -n devops port-forward svc/mcp-server 18001:8001`, 3 times alone, 3 times while a `k8s_status` request runs, and 3 times while a `gh_issue_triage` request runs
- **THEN** each response is HTTP 200 with `isError` false, and the median time of each group of requests next to another request is less than 1.5 times the median time of the requests alone. The result gives the throttled CFS periods of container `mcp-server` next to the times.
