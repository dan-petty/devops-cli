# Design

## Context

See `proposal.md` for the problem. The current path has four parts:

- `SubprocessDispatcher.dispatch` (`src/devops_cli/ai/mcp/dispatcher.py`) waits for a slot, computes the remaining time and calls `_run_child`.
- `SubprocessDispatcher._run_child` calls `run_subprocess`.
- `DefaultProcessRunner.run` in `src/devops_cli/core/process.py` calls `_run_child`, which waits in one `child.communicate(input, timeout=timeout)` call. A timeout or another error stops the tree through `_stop_tree`.
- `build_http_app` (`src/devops_cli/ai/mcp/remote.py`) sets `json_response=True` and `stateless_http=True`. The MCP SDK page records that either option switches cancellation off.

The installed SDKs are fastmcp 4.2.5, mcp 2.3.0 and anyio 4.16.0. A probe showed that a cancelled FastMCP `Client.call_tool` makes `anyio.from_thread.check_cancelled()` raise in the sync tool's worker thread and the tool stops. The same probe in a plain thread raises `NoEventLoopError`, a subclass of `RuntimeError`.

## Goals / Non-Goals

**Goals:**

- A stopped tool call stops its child tree and frees its slot before the tool timeout.
- A normal call keeps its exit code and combined output.
- A timeout keeps its stop and its slot release.
- A dispatch whose slot wait leaves no time starts no child.
- The streamable-http role endpoints keep the SDK cancellation active and keep per-client isolation.
- The stdio and SSE starts are testable without a patch of an SDK method.

**Non-Goals:**

- No check of the socket or the HTTP connection. The SDK already gives the cancellation signal.
- No async rewrite of the process runner. ADR 0051 keeps `ProcessRunner` as the one child-stop seam.
- No change to the tool timeouts, the slot counts or the pod stop grace.
- No new dependency.

## Decisions

### Poll the SDK cancellation probe in `ProcessRunner`

Add a keyword-only `cancel_probe: Callable[[], None] | None = None` to `ProcessRunner.run`, `DefaultProcessRunner.run`, `run_subprocess` and `_run_child`. When the probe is None, keep the one `communicate` call. When it is set, wait in slices of `0.1 s`:

1. Read the deadline with `clock.monotonic()` (the module seam, not `time.monotonic`).
2. Call `child.communicate(input if first else None, timeout=slice)`. Pass the input only on the first call; `Popen.communicate` raises `ValueError` when a later call sends non-empty input. Python 3.15 resumes the input from `Popen._input_offset`; a probe with a child that read stdin after two slice timeouts returned the full output.
3. On `subprocess.TimeoutExpired`, call the probe. When the probe raises, the existing `except BaseException` handler calls `_stop_tree` and re-raises.
4. When the deadline passes, re-raise the `TimeoutExpired`.

`0.1 s` gives a stopped child at most 0.1 s of extra run time before the stop starts. A test proves the slot with a second dispatch whose timeout is 5 s; it does not assert elapsed wall-clock time, because the repository refuses an elapsed upper bound in a test.

### The default probe belongs to the dispatcher

`src/devops_cli/ai/mcp/dispatcher.py` defines the default probe:

```
def _check_cancelled() -> None:
    from anyio.from_thread import check_cancelled
    try:
        check_cancelled()
    except RuntimeError:
        return
```

`NoEventLoopError` is a `RuntimeError` (`anyio/_core/_exceptions.py:137`), so a dispatch from a plain thread runs its child. The process runner stays independent of anyio and of the MCP SDK.

### The dispatcher passes the probe and returns 124 when no time is left

`SubprocessDispatcher._run_child` passes `cancel_probe=_check_cancelled`. The `finally` of `dispatch` releases the slot after a cancellation, a timeout or a normal result. A call that found a free slot at once has no `wait_start`; its child gets the whole timeout, even when the timeout is 0. Only a call that waited for its slot (`wait_start` is not None) computes `remaining`; when `remaining <= 0`, `dispatch` logs the no-slot warning and returns exit code 124 with the no-slot text, and starts no child.

`tests/ai/mcp/test_dispatcher_cancellation.py` uses the shared `process_fake` and builds no double. `ProcessCall` gets a `cancel_probe` field, and `ProcessFake.run` records the probe there. A `ProcessAnswer` answers, raises `TimeoutExpired`, or has a `side_effect` that calls `call.cancel_probe()` until it raises, as the test needs. The `stopped_call` test runs the dispatch in an AnyIO worker thread and cancels its task, so the default probe raises with no patch. The test does not start a real child, and no scenario of `mcp-dispatch` claims that a child ends; the `cancel_probe` test in `tests/core/test_process_contract.py` proves the real child stop. `docs/TESTING.md` keeps real child processes in that contract suite, and ADR 0051 names it as the proof of the tree stop, so the real-child case lives there and no new test file starts a child. `ProcessFake.run` accepts the same keyword and calls the probe once, in `_record_checked_call` (`ProcessFake.run` is at the ruff complexity limit), so the contract suite holds both runners. `run_subprocess` forwards `cancel_probe` only when it is set, so a runner with no such keyword, such as `CustomRunner` in `test_process_runner_seam`, keeps working. The test floor calls `reset_process_runner` at teardown.

### Turn both streamable-http options off

Set `json_response=False` and `stateless_http=False` in `build_http_app`. The SDK page says `json_response=True` on a modern connection and `stateless_http=True` on a legacy connection switch cancellation off. The installed server answered `initialize` with protocol `2025-11-25`, so both are needed. The docstring of `build_http_app` changes from "stateless and answers in JSON" to "one session for each client and answers in an event stream".

### The HTTP test opens a session and parses the event stream

With `stateless_http=False`, a bare `tools/list` POST answers 400 `Missing session ID` (probe output). The test helper:

1. Sends `initialize` to `/<role>/mcp` and reads `Mcp-Session-Id` from the answer.
2. Sends `notifications/initialized` with that header.
3. Sends each later request with the header and reads the `data:` line of the `text/event-stream` answer.

The probe returned 25 planning tools from the `data:` line. The existing tool list and tool call assertions stay. The wrong-token test still gets 401 before any session, and the health route stays plain JSON.

### The stdio and SSE starts use a runner seam

Add to `src/devops_cli/ai/mcp/server.py`:

- `FastMCPRunner` protocol with `run(transport: str, **options: Any) -> None`.
- `RealFastMCPRunner`, which calls `mcp.run(transport=transport, **options)`.
- `get_fastmcp_runner()`, `install_fastmcp_runner(runner)` and `remove_fastmcp_runner()`.

`run_mcp_server` calls `get_fastmcp_runner().run(transport="sse", host=host, port=port)` and `.run(transport="stdio", show_banner=False)`. Add `remove_fastmcp_runner` to the `devops_cli.ai.mcp.server` reset tuple in `tests/conftest.py`. The test installs a fake runner; it patches no `fastmcp.FastMCP.run` method.

### The failed-child test uses a 1 s timeout

`ProcessFake.run` reads `timeout=0` as no limit, but the real `communicate(timeout=0)` raises `TimeoutExpired` at once. The failed-child test (`test_a_call_whose_child_fails_gives_its_slot_back`) and its `mcp-dispatch` scenario use `timeout=1` for the second call, so the test does not rely on that fake reading. That call finds a free slot, so it never returns 124 for lack of time. The no-slot test keeps `timeout=0` for its second call, because the slot is busy and `acquire(timeout=0)` fails at once.

## Rejected alternatives

- **Check the socket for a disconnect.** The issue body rejects a socket check. The SDK cancels the handler and gives a plain `def` tool `anyio.from_thread.check_cancelled()` (`https://py.sdk.modelcontextprotocol.io/handlers/cancellation`). A socket check also misses a stdio call.
- **Kill the child in `dispatcher.py`.** ADR 0051 keeps `ProcessRunner` as the one child-stop seam (`docs/adr/0051-open-tools-own-child-stops-retries-subtasks-deadlines.md:52`), and a pre-commit rule refuses a `subprocess` call in `src/` outside `core/process.py`. The timeout stop already lives in `_run_child` there.
- **Keep `json_response=True` or `stateless_http=True` and wait for the timeout.** The child keeps its slot for the whole 300 s timeout, and two stopped `gh_issue_triage` calls fill both slots.
- **Turn only `json_response` off.** The installed server negotiated a legacy protocol, and the SDK page says `stateless_http=True` switches cancellation off on a legacy connection.
- **Return exit code 124 to the client on a cancellation.** The client has left; the call is cancelled, not timed out. The dispatch re-raises.
- **Patch `fastmcp.FastMCP.run` in the stdio test.** The patch depends on an SDK method that a version bump can change, and it cannot see the start options. `get_fastmcp_runner()` follows the `get_server_starter()` seam of `src/devops_cli/server/start.py`.

## Risks / Trade-offs

- **Stateful sessions hold memory.** FastMCP's default `session_idle_timeout="auto"` expires an idle session after 1800 s (`fastmcp/server/http.py:646`). The pod's 330 s stop grace covers a call in flight. A client that holds a GET event stream open can delay shutdown; the post-merge check reads the pod after a stopped call.
- **The polling loop wakes 10 times a second per running call.** A `gh_issue_triage` call takes about 150 s, so this is about 1500 wakeups against a process that waits on a pipe. The cost is small.
- **`communicate` retry depends on Python's input offset.** Python 3.15 resumes a partial input write on a later call; a probe with stdin confirmed the full output. A future Python that changes this would fail the process test.
- **A rollout ends the sessions of the old pod.** A session lives in the memory of one pod. The new pod does not know the old session ids, so a client that sends an old `Mcp-Session-Id` gets HTTP 404 (`Session not found`, probed with `stateless_http=False` on 2026-12-14) and must send `initialize` again. A call in flight keeps its pod through the rollout, because the old pod waits for it (the stop grace of 330 s), so no running call fails. The deployment comment and `docs/CLUSTER.md` no longer say that the server keeps no state; they give the reason for the rolling update as the call in flight. The `unknown_session` test proves the 404 and the new session. Only a call in flight survives a rollout; a later call of a long job does not, and the same holds for a client that is idle for more than 1800 s. A client with no retry on 404 fails its next call after a rollout. Two kinds of client meet this: the planning-role connection of Open WebUI, and the stage and implement jobs of the roadmap Service. `RoadmapMcpToolset` (`src/devops_cli/roadmap/mcp.py`) is their client (the tokens `DEVOPS_CLI_MCP_STAGE_TOKEN` and `DEVOPS_CLI_MCP_IMPLEMENT_TOKEN` in `src/devops_cli/k8s/cluster_secrets.py`). It opens one session in `__aenter__` and keeps it for the whole run. The MCP SDK client maps HTTP 404 with a session id to the error "Session terminated" and sends no new `initialize` (`mcp/client/streamable_http.py`), so every later remote call of such a job fails as a tool error. The job code that connects `RoadmapMcpToolset` to the role endpoints is not part of `src` yet, so no job fails today. This change does not fix the client: issue #9833 (start a new MCP session after a lost session) owns the `roadmap-mcp-client` requirement, the retry in `RoadmapMcpToolset` and its test, and it MUST land before a stage or implement job uses a role endpoint. The rollout scenario of `mcp-role-server` runs after the release.
- **A bare HTTP request now gets 400.** A client that sent no `initialize` worked under `stateless_http=True` and does not work now. Open WebUI initializes an MCP session, and the test helper shows the protocol.

## Open Questions

- **How many sessions does Open WebUI keep?** The server logs each new session and expires an idle one after 1800 s. The post-merge check counts the session log lines over one hour and files a follow-up issue if the count grows without bound.
