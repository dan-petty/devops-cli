## MODIFIED Requirements

### Requirement: One command runs at a time by default
A dispatcher that is built with no slot count SHALL run at most `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` commands at once, and that value SHALL be 1. The stdio server SHALL use such a dispatcher.

#### Scenario: The default concurrency
- **WHEN** `uv run pytest -q tests/commands/test_mcp_serve_stdio_and_sse.py -k own_slots` runs `devops mcp serve` with a stub start of FastMCP
- **THEN** its dispatcher has `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` slots, which is 1 in `src/devops_cli/config/defaults.py`.

## ADDED Requirements

### Requirement: The HTTP server runs two commands at the same time
`devops mcp serve --transport streamable-http` SHALL run its tools on a dispatcher with `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS` slots, and that value SHALL be 2, so one slow call does not hold back the calls of other clients. The stdio server SHALL keep `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` slots.

#### Scenario: Each server has its own slots
- **WHEN** `uv run pytest -q tests/commands/test_mcp_serve.py tests/commands/test_mcp_serve_stdio_and_sse.py -k own_slots` runs `devops mcp serve` with a stub start of FastMCP, and with `--transport streamable-http` and the `server_starter` fixture
- **THEN** the stdio server serves on `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` slots, and the streamable-http server on `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS` slots.

#### Scenario: Two calls run at the same time
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_dispatcher.py -k same_time` dispatches two commands on a dispatcher with `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS` slots, and the children wait on one barrier for two parties
- **THEN** both calls return their output, and the barrier does not break.

#### Scenario: Two calls next to each other
- **WHEN** after the release, an agent sends a JSON-RPC `tools/call` request for `gh_issue_view` to `/planning/mcp` with curl through `kubectl --context "$ctx" -n devops port-forward svc/mcp-server 18001:8001`, 3 times alone, 3 times while a `k8s_status` request runs, and 3 times while a `gh_issue_triage` request runs
- **THEN** each response is HTTP 200 with `isError` false, and the median time of each group of requests next to another request is less than 1.5 times the median time of the requests alone.

### Requirement: The wait for a slot counts against the timeout of the call
The dispatcher SHALL wait for a free slot for at most the timeout of the call, and SHALL give the child only the part of the timeout that the wait left. When no slot is free within the timeout, the call SHALL start no child and SHALL return exit code 124 and a message that names the command.

#### Scenario: No free slot
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_dispatcher.py -k no_free_slot` dispatches a slow command on a dispatcher with one slot, and then a second command with a timeout of 0 s
- **THEN** the second call returns exit code 124 and `No command slot was free within 0 seconds: devops gh issue view 1`, and no child starts.

#### Scenario: A failed child frees its slot
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_dispatcher.py -k slot_back` makes the child of a call on one slot time out, or fail to start, and then dispatches a second call with a timeout of 0 s
- **THEN** the second call returns the output of its child, not 124.

#### Scenario: The child gets the rest of the timeout
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_dispatcher.py -k part_of_the_timeout` dispatches a command with a timeout of 5 s while a slow command holds the one slot, and the `clock` fixture moves 1 s when the call starts its wait
- **THEN** the child of the second call gets a timeout of 4 s, and both calls return their output.
