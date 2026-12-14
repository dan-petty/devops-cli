# Tasks

## 1. Process runner cancellation

- [x] 1.1 Write the failing tests in `tests/core/test_process_contract.py`, the contract suite of the process runner (`docs/TESTING.md` keeps real child processes there and ADR 0051 names it as the proof of the tree stop): a real `sleep` child and a probe that raises after two polls, and the child tree ends while the runner raises the probe error. Name the test `cancel_probe`, bind the error with `pytest.raises(...) as` (the ast-grep rule `test-pytest-raises-checks-error` needs it), and mark it `real_sleep`, `process_table` and `live("sleep")`, as the neighbor tests do. Add a `cancel_probe` case for `ProcessFake`: the fake calls the probe once and raises its error, and the recorded `ProcessCall` holds the probe.
  - Verification: `$ uv run pytest -q -n 4 tests/core/test_process_contract.py -k cancel_probe`
- [x] 1.2 Add the keyword-only `cancel_probe` to `ProcessRunner.run`, `DefaultProcessRunner.run`, `run_subprocess` and `_run_child` in `src/devops_cli/core/process.py`; wait in 0.1 s `communicate` slices; stop the child tree and re-raise when the probe raises. `run_subprocess` forwards `cancel_probe` to the runner only when it is set, so a runner with no such keyword (`CustomRunner` in `tests/core/test_process.py::test_process_runner_seam`) keeps working and that test needs no change. Add the `cancel_probe` field to `ProcessCall` and the same keyword to `ProcessFake.run` in `tests/support/fakes/process.py`: the fake records the probe on the call and calls it once before it answers. Call the probe in `_record_checked_call`, because `ProcessFake.run` is at the ruff complexity limit of 10.
  - Verification: `$ uv run pytest -q -n 4 tests/core/test_process_contract.py tests/core/test_process.py`

## 2. Dispatcher cancellation and slot

- [x] 2.1 Write the failing tests in `tests/ai/mcp/test_dispatcher_cancellation.py` named `stopped_call`, `normal_child`, `default_probe` and `timeout_slot`, with the shared `process_fake` (`tests/support/fakes/process.py`; `docs/TESTING.md` allows no double of an edge in a test), which answers, raises `TimeoutExpired`, or runs a `side_effect` that calls `call.cancel_probe` until it raises (`stopped_call` runs the dispatch in an AnyIO worker thread with `anyio.to_thread.run_sync` and cancels its task; `default_probe` dispatches from a plain thread and the `side_effect` calls the probe, so no test imports `_check_cancelled`); update `tests/ai/mcp/test_mcp_dispatcher.py` so `slot_back` gives the second call `timeout=1`, and add `no_time_left`.
  - Verification: `$ uv run pytest -q -n 4 tests/ai/mcp/test_dispatcher_cancellation.py tests/ai/mcp/test_mcp_dispatcher.py`
- [x] 2.2 Add `_check_cancelled`, pass `cancel_probe` to `run_subprocess`, return exit code 124 with the no-slot text when a call that waited for its slot (`wait_start` is not None) has `remaining <= 0` (a call that found a free slot at once keeps the whole timeout), and keep the timeout and `OSError` handling in `src/devops_cli/ai/mcp/dispatcher.py`.
  - Verification: `$ uv run pytest -q -n 4 tests/ai/mcp/test_dispatcher_cancellation.py tests/ai/mcp/test_mcp_dispatcher.py tests/core/test_process.py`

## 3. Streamable-http options and event-stream sessions

- [x] 3.1 Write the failing tests in `tests/ai/mcp/test_mcp_http.py`: an `initialize` and `notifications/initialized` helper, the `Mcp-Session-Id` header, a `data:` line parser, and the tests `own_session`, `event_stream` and `unknown_session` (a session id that the app never gave gets HTTP 404, and a new `initialize` works). The event stream proves `json_response=False` and the session id proves `stateless_http=False`, so no test patches `build_role_server` (`docs/TESTING.md` forbids a patch of a `devops_cli` name). Move the three tests that send a bare `tools/list` or `tools/call` (`test_each_role_endpoint_lists_the_tools_of_its_role`, `test_a_mutating_tool_called_by_name_on_a_job_endpoint_is_unknown`, `test_a_tool_call_is_logged_with_its_role_and_no_argument`) to the helper, because a bare request now gets HTTP 400.
  - Verification: `$ uv run pytest -q -n 4 tests/ai/mcp/test_mcp_http.py -k "own_session or event_stream or unknown_session"`
- [x] 3.2 Set `json_response=False` and `stateless_http=False` in `build_http_app` in `src/devops_cli/ai/mcp/remote.py`, and change the `build_http_app` docstring to the per-client session and event-stream answer.
  - Verification: `$ uv run pytest -q -n 4 tests/ai/mcp/test_mcp_http.py`

## 4. MCP stdio runner seam

- [x] 4.1 Write the failing tests in `tests/commands/test_mcp_serve_stdio_and_sse.py`: add `FakeFastMCPRunner` and the fixture `fastmcp_runner` in `tests/support/fakes/fastmcp.py` (as `tests/support/fakes/server.py` does for the server starter), use the fixture in the module, name the stdio test `fake_runner`, and remove every `patch("fastmcp.FastMCP.run")` call from the module.
  - Verification: `$ uv run pytest -q -n 4 tests/commands/test_mcp_serve_stdio_and_sse.py -k fake_runner`
- [x] 4.2 Add `FastMCPRunner`, `RealFastMCPRunner`, `get_fastmcp_runner`, `install_fastmcp_runner` and `remove_fastmcp_runner` to `src/devops_cli/ai/mcp/server.py`; start the stdio and SSE transports through it; add `remove_fastmcp_runner` to the `devops_cli.ai.mcp.server` reset tuple in `tests/conftest.py`.
  - Verification: `$ uv run pytest -q -n 4 tests/commands/test_mcp_serve_stdio_and_sse.py`

## 5. Documents

- [x] 5.1 Update the MCP server section of `docs/CLUSTER.md` and the comment about state in `k8s/devops/mcp-server/deployment.yaml`: replace "The server keeps no state" and "each endpoint is stateless" with the sentence "Each client has a session in the memory of its pod." in `docs/CLUSTER.md` and a session in the memory of each pod in the comment, a session that a rollout ends (the client gets HTTP 404 and sends `initialize` again), an event-stream answer, and a stopped call that stops its child and frees its slot. Say that only a call in flight survives a rollout, and that a later call of a long job, or a call after an idle time of 1800 s, gets HTTP 404 until its client sends `initialize` again; name the stage and implement jobs (`RoadmapMcpToolset`) as such clients, with follow-up issue #9833 for their retry. Keep the reason for the rolling update: a running call keeps its pod until it ends.
  - Verification: `$ ! grep -rn "keeps no state\|is stateless" docs/CLUSTER.md k8s/devops/mcp-server/deployment.yaml && grep -q "Each client has a session in the memory of its pod" docs/CLUSTER.md` (fails before the edit) and `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, set `ctx=$(uv run devops config get k8s.context)` and `tok=$(uv run keyring get devops-cli mcp_token)`, start `kubectl --context "$ctx" -n devops port-forward svc/mcp-server 18001:8001 &`, and send JSON-RPC requests to `/planning/mcp` with curl. Send `initialize`, keep the `Mcp-Session-Id` header, start a `gh_issue_triage` call with `timeout 5` so the client stops the call, then send a `gh_issue_view` call and read `jq .result.isError`; stop the port-forward. In the same comment on #9787, post the HTTP status, the `isError` value and the duration of the `gh_issue_view` call, and the count from `kubectl --context "$ctx" -n devops logs deployment/mcp-server --since=1h | grep -c "Created new transport"`. Limit: the `gh_issue_view` call is HTTP 200 with `isError` false in less than 5 s, the commands print no token, and a session count that grows without bound gets a follow-up issue for a shorter session idle timeout.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
