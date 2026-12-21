# mcp-role-server Specification

## Purpose
The streamable HTTP transport of `devops mcp serve` serves one endpoint for each job role, behind one bearer token, so a job reaches only the read-only tools of its role.

## Requirements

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

### Requirement: A job role holds only the read-only tools that its table names
A job role SHALL hold a tool only when the role table names it and the exposure table marks it read-only. A tool that no table names, or that is not read-only, SHALL be unknown on every job endpoint, so a call by name SHALL fail before any handler runs. A name in a table that no tool carries SHALL stop the server from starting.

#### Scenario: A mutating tool called by name
- **WHEN** a client with the token calls `gh_issue_create` on `/planning/mcp`
- **THEN** the result is an error that names an unknown tool, and no command runs

#### Scenario: A tool outside the role
- **WHEN** a client calls `k8s_pods` on `/review/mcp`
- **THEN** the result is an error that names an unknown tool

#### Scenario: A table names a tool that does not exist
- **WHEN** a role table names a tool that the catalogue lacks
- **THEN** building the role server raises an error that names the tool

### Requirement: A connection shares no state with another connection
A role server SHALL offer no resource, no prompt and no `hydrate_tool_domain`. The tools of a role SHALL not change when a caller hydrates a domain on the stdio server. Each client SHALL have a session of its own, and no tool list or state of one session SHALL reach another.

#### Scenario: Hydration does not leak
- **WHEN** a client hydrates the `docker` domain on the stdio server
- **THEN** the tool list of every role endpoint is the same as before

#### Scenario: Each client has its own session
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_http.py -k own_session` opens a session on `/planning/mcp` and a second client opens a session on the same endpoint
- **THEN** the two sessions have different session ids, and each `tools/list` holds the 25 planning tools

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

### Requirement: A request without the token is refused before a tool runs
Every request to a role endpoint SHALL carry `Authorization: Bearer <token>`. The server SHALL compare the token in constant time and SHALL answer 401 with a `WWW-Authenticate: Bearer` header for a missing, wrong or non-bearer credential, before any tool runs.

#### Scenario: A wrong token
- **WHEN** a client posts a `tools/call` with a wrong token
- **THEN** the answer is 401, and the audit log holds no tool call

#### Scenario: No token
- **WHEN** a client posts a `tools/list` with no `Authorization` header
- **THEN** the answer is 401

### Requirement: Each tool call is logged with its role and no argument
The server SHALL log the role and the tool name of each call, including a call that the argument contract refuses, and SHALL log no argument value. The brain role SHALL also log the client, the outcome and the duration.

#### Scenario: A call is logged
- **WHEN** a client calls `pr_diff` on `/review/mcp`
- **THEN** the log holds `MCP tool call: role=review tool=pr_diff` and no argument

#### Scenario: A brain call is logged
- **WHEN** a client calls `brain_search` on `/brain/mcp`
- **THEN** the log holds the role, the tool, the client `ws-1`, the outcome and the duration, and no argument

### Requirement: A read-only tool publishes no option that writes
A tool that the exposure table marks read-only SHALL publish no option whose description holds `resolve`, `write`, `delete` or `create`. The word SHALL count as a whole word in its base, `-s` or `-ing` form and in any letter case. A past form such as `resolved` SHALL NOT count.

#### Scenario: A read-only tool with a writing option
- **WHEN** A test reads the published schema of a read-only tool, and one option description is `Write findings to this path.`
- **THEN** The test reports the tool and the option.

#### Scenario: A tool that is not read-only
- **WHEN** A test reads the published schema of a tool that is not read-only, and one option description is `Automatically resolve review threads.`
- **THEN** The test reports nothing.

#### Scenario: A past form of a write verb
- **WHEN** A test reads the published schema of a read-only tool, and one option description is `Inherited policies are resolved via 'extends'.`
- **THEN** The test reports nothing.

#### Scenario: The published tools
- **WHEN** A test reads the published schema of every tool that the server registers
- **THEN** No read-only tool has an option that the rule reports.

### Requirement: A read-only tool publishes no option for a file that its command writes
The tools `scan_injection` and `tf_plan` SHALL be marked read-only. They SHALL publish no `sarif` option and no `out` option. The commands `devops scan injection` and `devops tf plan` SHALL keep the options `--sarif` and `--out`.

#### Scenario: The published injection scan and plan tools
- **WHEN** A test reads the published tools `scan_injection` and `tf_plan`
- **THEN** Both read-only flags are true, and the schemas hold no `sarif` property and no `out` property.

#### Scenario: The injection scan and plan commands
- **WHEN** A test reads the options of `devops scan injection` and `devops tf plan`
- **THEN** The options include `--sarif` and `--out`.

### Requirement: The implementation role holds no threat-intelligence lookup
The implementation role MUST NOT hold `security_intel_network` or `security_intel_package`, the two tools that send a value the model gives to a threat-intelligence service outside the project.

#### Scenario: The implementation role holds no security lookup
- **WHEN** A test calls `tools_for_role` for the implementation role with the catalogue of the server.
- **THEN** The returned names hold neither `security_intel_network` nor `security_intel_package`, and the role holds 16 tools.

#### Scenario: The planning and review roles keep the lookups
- **WHEN** A test calls `tools_for_role` for the planning role and for the review role.
- **THEN** Each returned list holds `security_intel_network` and `security_intel_package`.

### Requirement: The brain domain lists its tools by role
The stdio MCP server SHALL list `brain_search`, `brain_show`, `brain_list`, `brain_digest`, `brain_add`, `brain_update` and `brain_feedback` after `hydrate_tool_domain brain`, the `ops` role SHALL hold all seven, each job role SHALL hold `brain_search` and `brain_show` only, and the role `brain` SHALL hold all seven.

#### Scenario: Hydrate the brain domain and build a role server
- **WHEN** A test hydrates `brain` on the stdio server, asks `tools_for_role` for the `ops` role and the `brain` role, and builds the implementation role server.
- **THEN** The stdio server, the `ops` role and the `brain` role hold the seven brain tools, and the implementation server holds `brain_search` and `brain_show` only.

### Requirement: The tools that keep a writing option are not read-only
The tools `pr_check_readiness`, `roadmap_refine` and `roadmap_run` SHALL be marked not read-only. They SHALL publish the options `auto_resolve`, `confirm` and `confirm` respectively. The command `devops pr check-readiness` SHALL keep the option `--auto-resolve`.

#### Scenario: The readiness tool
- **WHEN** A test reads the published tool `pr_check_readiness`
- **THEN** Its read-only flag is false, and its schema holds `auto_resolve`.

#### Scenario: The refine and run tools
- **WHEN** A test reads the published tools `roadmap_refine` and `roadmap_run`
- **THEN** Both read-only flags are false, and the schemas hold `confirm` and `confirm`.

#### Scenario: The readiness command
- **WHEN** A test reads the options of `devops pr check-readiness`
- **THEN** The options include `--auto-resolve`.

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
- **THEN** the first request gets HTTP 404, and the new session lists the 25 planning tools.

### Requirement: A role endpoint answers in an event stream
A role endpoint SHALL answer a `tools/list` and a `tools/call` as a `text/event-stream` whose `data:` line holds the JSON-RPC result.

#### Scenario: A tool list and a tool call over an event stream
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_http.py -k event_stream` opens a session on `/planning/mcp` and sends `tools/list` and `tools/call`
- **THEN** each answer is `text/event-stream`, and its `data:` line holds the 25 planning tools and the call result

### Requirement: A role endpoint keeps the cancellation signal
The streamable-http server SHALL build each role app with `json_response=False` and `stateless_http=False`, so the MCP SDK keeps cancellation active for each role.

#### Scenario: The role app options
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_http.py -k "own_session or event_stream"` opens a session on `/planning/mcp`
- **THEN** the answer to `initialize` holds an `Mcp-Session-Id` header (`stateless_http=False`), and the later answers are `text/event-stream` (`json_response=False`)
