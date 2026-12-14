# Proposal: #9787

## Why

When an MCP client stops a tool call, the streamable-http server keeps the command child and its dispatcher slot until the tool timeout. Two stopped `gh_issue_triage` calls fill both HTTP slots, and every other call waits and returns exit code 124. The server must stop the child and free the slot when the call ends.

## What Changes

- The process runner gains a keyword-only cancellation probe. While a child runs, the runner polls the probe. When the probe raises, the runner stops the child process tree and re-raises the cancellation.
- `SubprocessDispatcher` passes the MCP SDK cancellation probe to the process runner. A stopped call stops its child and releases its slot in the existing `finally`. The default probe calls `anyio.from_thread.check_cancelled()` and treats the `RuntimeError` outside an AnyIO worker thread as no cancellation.
- A dispatch whose wait for a slot leaves no time returns exit code 124 and starts no child.
- The streamable-http role apps set `json_response=False` and `stateless_http=False`, so the MCP SDK keeps cancellation active. Each client gets a session of its own, and no session shares tools or state with another.
- The HTTP tests open a session and parse the `text/event-stream` answer. The tests keep the tool list and the tool call results.
- `devops mcp serve` starts the stdio and SSE transports through a `FastMCPRunner` seam, as `devops serve` starts uvicorn through `get_server_starter()`.
- The failed-child test and its `mcp-dispatch` scenario give the second call a 1 s timeout, because the real `communicate(timeout=0)` raises at once while `ProcessFake` reads 0 as no limit.
- The post-release scenarios that send a bare `tools/call` with curl (`mcp-dispatch`, `mcp-role-server` and `k8s-logs`) open a session first, because a bare request now gets HTTP 400. A client that holds a session id of an old pod gets HTTP 404 after a rollout and sends `initialize` again.
- The requirement "The HTTP server runs two commands at the same time" says "so each of two children that start at once gets one core" (owner item, from reviews of #9825).
- `docs/CLUSTER.md` and the comment of `k8s/devops/mcp-server/deployment.yaml` tell the per-client session, the event-stream answer and the child stop, and no longer say that the server keeps no state.

The change carries a spec delta because the MCP server behavior changes: a role endpoint answers in an event stream, a client gets a session of its own, and a stopped call stops its child and frees its slot. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `mcp-dispatch`: a stopped call stops its child and frees its slot; a wait that leaves no time starts no child; the failed-child test uses a 1 s timeout; the CPU wording of the two-command requirement; the post-release scenario opens a session.
- `k8s-logs`: the post-release scenario of the MCP tool opens a session.
- `mcp-role-server`: a role endpoint keeps the SDK cancellation active, answers in an event stream, and keeps a session for each client with no shared state; an unknown session gets HTTP 404 after a rollout.
- `process-seam`: the process runner polls a cancellation probe and stops the child tree when the probe raises.
- `command-test-seams`: the MCP stdio and SSE starts go through an installed FastMCP runner.

## Impact

- `src/devops_cli/core/process.py`, `src/devops_cli/ai/mcp/dispatcher.py`, `src/devops_cli/ai/mcp/remote.py` and `src/devops_cli/ai/mcp/server.py`.
- `tests/core/test_process_contract.py`, `tests/support/fakes/process.py`, `tests/ai/mcp/test_dispatcher_cancellation.py` (new), `tests/ai/mcp/test_remote_server_options.py` (new), `tests/ai/mcp/test_mcp_dispatcher.py`, `tests/ai/mcp/test_mcp_http.py`, `tests/commands/test_mcp_serve_stdio_and_sse.py` and the process reset list in `tests/conftest.py`.
- `docs/CLUSTER.md` (MCP server) and `k8s/devops/mcp-server/deployment.yaml` (a comment only).
- No new dependency. The MCP SDK gives the cancellation signal; the change adds the child stop and the slot release.

## Feasibility

Read on 2026-12-14:

- `uv run python` reports fastmcp 4.2.5, mcp 2.3.0 and anyio 4.16.0.
- `anyio.from_thread.check_cancelled()` raises `NoEventLoopError`, a subclass of `RuntimeError`, in a plain thread. In the AnyIO worker thread of a cancelled sync tool, it raises `CancelledError` and the tool stops: a probe tool made 10 checks and then ended after the client task was cancelled.
- The MCP Python SDK page `https://py.sdk.modelcontextprotocol.io/handlers/cancellation` (fetched 2026-12-14) records that a plain `def` tool must call `anyio.from_thread.check_cancelled()` and that `json_response=True` on a modern connection and `stateless_http=True` on a legacy connection switch cancellation off. The installed SDK negotiated protocol `2025-11-25` in an `initialize` answer, so both options must be false.
- `build_http_app` in `src/devops_cli/ai/mcp/remote.py` sets `json_response=True` and `stateless_http=True`.
- `SubprocessDispatcher._run_child` in `src/devops_cli/ai/mcp/dispatcher.py` starts the child through `run_subprocess`, and `_run_child` in `src/devops_cli/core/process.py` waits in one `communicate` call with no cancellation probe.
- `ProcessFake.run` in `tests/support/fakes/process.py` reads `timeout=0` as no limit, and `test_a_call_whose_child_fails_gives_its_slot_back` gives the second call `timeout=0`.
- the SSE and stdio branches of `src/devops_cli/ai/mcp/server.py` call `mcp.run` directly, while `get_server_starter` in `src/devops_cli/server/start.py` gives the starter seam that `devops serve` uses.
- `openspec/specs/mcp-role-server/spec.md:35` says the endpoints are stateless.
- With `stateless_http=False`, a bare `tools/list` POST answers 400 `Missing session ID`. An `initialize` request, a `notifications/initialized` request and a `tools/list` request with the `Mcp-Session-Id` header answer `text/event-stream` with 25 planning tools. The HTTP test must open a session and parse the `data:` line.

The premise holds. The child stop and the slot release are necessary, and the HTTP test needs a session and an event-stream parser.

## Existing Tool Considered

The MCP Python SDK (`https://deps.dev/pypi/mcp`), MIT and maintained, gives the cancellation signal. Its alternatives block records what it lacks: nothing interrupts a thread from outside, a `def` tool that never asks runs to the end, and `json_response=True` or `stateless_http=True` switches cancellation off. The SDK stops no child and frees no dispatcher slot, so `ProcessRunner` must do both.

The change adds about 30 lines to `src/devops_cli/core/process.py` and a keyword-only probe, with no new dependency. The written cost is about 3k tokens and half a day to build, keep and fix. Internal code deleted: none; the change replaces the one-shot `communicate` wait and the direct `mcp.run` calls with seams.
