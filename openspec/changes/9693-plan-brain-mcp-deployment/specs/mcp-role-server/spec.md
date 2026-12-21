## MODIFIED Requirements

### Requirement: The HTTP transport serves one endpoint for each job role
`devops mcp serve --transport streamable-http` SHALL serve `/planning/mcp`, `/implementation/mcp` and `/review/mcp`. Each path SHALL be a separate server that holds only the tools of its role. With the option `--role brain`, the command SHALL serve only `/brain/mcp`. The `ops` role and any other path SHALL have no endpoint and give 404.

#### Scenario: Two roles list different tools
- **WHEN** a client with the token lists the tools of `/planning/mcp` and of `/review/mcp`
- **THEN** the lists differ, and `review` holds fewer tools than `planning`

#### Scenario: A path that is no job role
- **WHEN** a client with the token posts to `/ops/mcp` or to `/mcp`
- **THEN** the answer is 404

#### Scenario: The brain role serves one path
- **WHEN** a test starts the server with `--role brain` and posts to `/brain/mcp` and to `/planning/mcp`
- **THEN** `/brain/mcp` answers and `/planning/mcp` gives 404

### Requirement: The remote transport needs a bearer token to start
The `streamable-http` transport SHALL refuse to start, and its dry run SHALL refuse, when the credential of its role is unset or has fewer than 32 characters. The credential of a job role is `mcp.token`. The credential of the role `brain` is `roadmap.brain.token`. It SHALL refuse a host that is not loopback unless `--allow-remote` is set.

#### Scenario: No token
- **WHEN** a user runs `devops mcp serve --transport streamable-http` with no `DEVOPS_CLI_MCP_TOKEN`
- **THEN** the command exits 1 with an error that names `mcp.token`, and no server starts

#### Scenario: A short token
- **WHEN** the token has 5 characters
- **THEN** the start is refused with an error that names the minimum length

#### Scenario: No brain token
- **WHEN** a user runs the command with `--role brain` and no `roadmap.brain.token`
- **THEN** the command exits 1 with an error that names `roadmap.brain.token`, and no server starts

### Requirement: Each tool call is logged with its role and no argument
The server SHALL log the role and the tool name of each call, including a call that the argument contract refuses, and SHALL log no argument value. The brain role SHALL also log the client, the outcome and the duration.

#### Scenario: A call is logged
- **WHEN** a client calls `pr_diff` on `/review/mcp`
- **THEN** the log holds `MCP tool call: role=review tool=pr_diff` and no argument

#### Scenario: A brain call is logged
- **WHEN** a client calls `brain_search` on `/brain/mcp`
- **THEN** the log holds the role, the tool, the client `ws-1`, the outcome and the duration, and no argument

### Requirement: The brain domain lists its tools by role
The stdio MCP server SHALL list `brain_search`, `brain_show`, `brain_list`, `brain_digest`, `brain_add`, `brain_update` and `brain_feedback` after `hydrate_tool_domain brain`, the `ops` role SHALL hold all seven, each job role SHALL hold `brain_search` and `brain_show` only, and the role `brain` SHALL hold all seven.

#### Scenario: Hydrate the brain domain and build a role server
- **WHEN** A test hydrates `brain` on the stdio server, asks `tools_for_role` for the `ops` role and the `brain` role, and builds the implementation role server.
- **THEN** The stdio server, the `ops` role and the `brain` role hold the seven brain tools, and the implementation server holds `brain_search` and `brain_show` only.
