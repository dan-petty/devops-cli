# Proposal: #11906

## Why
`tests/commands/test_mcp_serve.py` starts the streamable HTTP server in the process of the tests, with a fake server start. `serve_streamable_http` puts a handler on the logger `devops_cli.ai.mcp.remote` and switches `propagate` off. No test took this back. The handler keeps the `stderr` of its test, which is closed later, so each later MCP call of the same worker printed `--- Logging error ---` into the output of another test. `tests/commands/test_brain_notes.py` then failed, in some shards only.

## What Changes
- A fixture of `test_mcp_serve.py` gives the logger back after each test: its handlers, its level and `propagate`.
- The product code does not change. A server process has one `stderr` for its whole life.

## Capabilities
None. No behavior of the product changes, so the change sets `skip_specs: true`.

## Impact
`tests/commands/test_mcp_serve.py`.

## Feasibility
On `main` at `6c3902c93`, the two test files in one process give `2 failed, 49 passed`. With the fixture they give `51 passed`.

## Existing Tool Considered
A fixture of pytest does the work. No new tool is necessary.
