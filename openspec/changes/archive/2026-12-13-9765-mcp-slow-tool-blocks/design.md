# Design

## Decisions

- **Two slots, not more.** Two `gh issue triage` children and the server need about 355 + 2 × 400 MiB, which is below the new limit of 1536Mi. A third slot would need a limit of about 2 GiB for a case that the measurements did not show.
- **Two slots for the HTTP server only.** The pod has a read-only root, a read-only config and no git work tree, so two commands cannot race there. A workstation has a git work tree and a config file that a command can write, so the stdio server keeps one slot (#8518). `run_mcp_server` installs the dispatcher with two slots before it starts the HTTP server.
- **The wait for a slot has a bound.** A call waits for a slot for at most its timeout and gives its child the rest, so a call takes at most its timeout plus the stop of a timed-out child (up to 9 s), and a queued call also stops before the stop grace ends. A call that a client abandons holds its slot until its own timeout ends, because the dispatcher does not know that the client left. The bound keeps such a call from holding back the queue for longer than one timeout.
- **The HTTP server starts through the server-start seam.** `serve_streamable_http` calls `get_server_starter().start(...)`, as `devops serve` does. So a test reads the slots of the streamable-http server through the `server_starter` fixture, and patches no devops-cli function (docs/TESTING.md).
- **A preStop sleep of 5 s.** On SIGTERM, uvicorn closes its port at once, while the removal of the endpoint takes time to reach each node. The sleep (`CONST_MCP_SERVER_PRESTOP_SLEEP_SECONDS`), as for Deployment `roadmap-service`, lets the endpoint leave the Service first, so no new connection meets a closed port.
- **The grace is a constant with a relation test.** `CONST_MCP_SERVER_STOP_GRACE_SECONDS` names the value, the manifest names the constant in a comment, and the test compares the constant with the timeout of each tool that a role endpoint serves. The test reads no manifest, as for `CONST_SERVICE_STOP_GRACE_SECONDS`.
- **A tool with no row of the exposure table counts as 300 s.** The tools of the server module use `DEFAULT_MCP_TOOL_TIMEOUT_SECONDS` or shorter timeouts, so the test takes that value for each of them.
- **The request follows the use.** The request of 512Mi is above the memory that the server holds when it waits, so the scheduler counts the pod as it runs.

## Rejected alternatives

- **Remove `gh_issue_triage` from the planning role.** Every job role holds it, and #9741 and #9767 change the role tables. With one store and two slots, the tool no longer holds back other calls.
- **Limit the tool timeout of the network server to 30 s.** Real GitHub reads take longer than 30 s, so calls would fail.
- **A slot pool for each role.** Each pool would need its own memory, and one shared pool of two slots already lets a second client run.
