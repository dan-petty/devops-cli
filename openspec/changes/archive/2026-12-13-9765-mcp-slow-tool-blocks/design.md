# Design

## Decisions

- **Two slots, not more.** Two `gh issue triage` children and the server need about 355 + 2 × 400 MiB, which is below the new limit of 1536Mi. A third slot would need a limit of about 2 GiB for a case that the measurements did not show.
- **The grace is a constant with a relation test.** `CONST_MCP_SERVER_STOP_GRACE_SECONDS` names the value, the manifest names the constant in a comment, and the test compares the constant with the timeout of each tool that a role endpoint serves. The test reads no manifest, as for `CONST_SERVICE_STOP_GRACE_SECONDS`.
- **A tool with no row of the exposure table counts as 300 s.** The tools of the server module use `DEFAULT_MCP_TOOL_TIMEOUT_SECONDS` or shorter timeouts, so the test takes that value for each of them.
- **The request follows the use.** The request of 512Mi is above the memory that the server holds when it waits, so the scheduler counts the pod as it runs.

## Rejected alternatives

- **Remove `gh_issue_triage` from the planning role.** Every job role holds it, and #9741 and #9767 change the role tables. With one store and two slots, the tool no longer holds back other calls.
- **Limit the tool timeout of the network server to 30 s.** Real GitHub reads take longer than 30 s, so calls would fail.
- **A slot pool for each role.** Each pool would need its own memory, and one shared pool of two slots already lets a second client run.
