# Proposal

## Why

`RoadmapMcpToolset` (`src/devops_cli/roadmap/mcp.py`) opens one MCP session for a whole roadmap job. With `stateless_http` disabled (#9787), a session lives in the memory of one pod. After a rollout or an idle timeout, the server answers a call with HTTP 404, which the MCP SDK turns into `"Session terminated"` without sending `initialize` again, causing every subsequent remote call of the job to fail.

## What Changes

- Detect MCP SDK `"Session terminated"` errors in `RoadmapMcpToolset.call_tool` (including wrapped `ModelRetry` and `ExceptionGroup` chains).
- Log one warning naming the lost session, close the dead session, open a new session with no session ID, and repeat the call at most once per `call_tool` invocation inside the existing `roadmap.mcp.timeout_seconds` timeout.
- Add offline tests in `tests/roadmap/test_roadmap_mcp_session_retry.py` using an in-process fake streamable HTTP MCP server.
- Add the lost-session re-initialization requirement to `roadmap-mcp-client`.

## Impact

- `src/devops_cli/roadmap/mcp.py`
- `tests/roadmap/test_roadmap_mcp_session_retry.py`
- `openspec/specs/roadmap-mcp-client/spec.md`
