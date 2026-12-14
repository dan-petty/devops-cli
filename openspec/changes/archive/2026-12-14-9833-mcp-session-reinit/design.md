# Design

## Decisions

### Match only the MCP SDK lost-session error

Walk the exception, `__cause__`, `__context__`, and `BaseExceptionGroup.exceptions` for an `McpError` whose `error.message` equals `"Session terminated"` (case-insensitive). Local tool outputs and HTTP 500 errors do not produce that `McpError` and therefore trigger no session reset.

### Reopen the session on the same toolset under `_enter_lock`

Close `_exit_stack`, clear cached session attributes, and call `_open_session()` under `_enter_lock`. Because `StreamableHttpTransport.connect_session` resets `_session_id = None` and creates a fresh HTTP client and streamable HTTP session, the new handshake sends `initialize` with no `mcp-session-id` header while keeping the same toolset instance, local tool names, and timeout.

### Keep one timeout and one retry per call

Wrap both the initial call and the single re-initialization plus repeated call inside the single `asyncio.timeout(self._timeout_seconds)` block of `call_tool`. A slow second `initialize` trips `TimeoutError` and prevents the repeated tool call.
