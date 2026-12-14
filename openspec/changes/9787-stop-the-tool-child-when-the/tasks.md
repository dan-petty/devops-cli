# Tasks

## 1. Process runner cancellation

- [ ] 1.1 Write the failing tests in `tests/core/test_process_contract.py`, the contract suite of the process runner (`docs/TESTING.md` keeps real child processes there and ADR 0051 names it as the proof of the tree stop): a real `sleep` child and a probe that raises after two polls, and the child tree ends while the runner raises the probe error. Name the test `cancel_probe`, and mark it `real_sleep`, `process_table` and `live("sleep")`, as the neighbor tests do. Add a `cancel_probe` case for `ProcessFake`: the fake calls the probe once and raises its error.
  - Verification: `$ uv run pytest -q -n 4 tests/core/test_process_contract.py -k cancel_probe`
- [ ] 1.2 Add the keyword-only `cancel_probe` to `ProcessRunner.run`, `DefaultProcessRunner.run`, `run_subprocess` and `_run_child` in `src/devops_cli/core/process.py`; wait in 0.1 s `communicate` slices; stop the child tree and re-raise when the probe raises. Add the same keyword to `ProcessFake.run` in `tests/support/fakes/process.py`: the fake calls the probe once before it answers.
  - Verification: `$ uv run pytest -q -n 4 tests/core/test_process_contract.py`

## 2. Dispatcher cancellation and slot

- [ ] 2.1 Write the failing tests in `tests/ai/mcp/test_dispatcher_cancellation.py` named `stopped_call`, `normal_child`, `default_probe` and `timeout_slot`, with a small `ProcessRunner` fake whose `run` records the request and calls `cancel_probe`; update `tests/ai/mcp/test_mcp_dispatcher.py` so `slot_back` gives the second call `timeout=1`, and add `no_time_left`.
  - Verification: `$ uv run pytest -q -n 4 tests/ai/mcp/test_dispatcher_cancellation.py tests/ai/mcp/test_mcp_dispatcher.py`
- [ ] 2.2 Add `_check_cancelled`, pass `cancel_probe` to `run_subprocess`, return exit code 124 with the no-slot text when `remaining <= 0`, and keep the timeout and `OSError` handling in `src/devops_cli/ai/mcp/dispatcher.py`.
  - Verification: `$ uv run pytest -q -n 4 tests/ai/mcp/test_dispatcher_cancellation.py tests/ai/mcp/test_mcp_dispatcher.py`

## 3. Streamable-http options and event-stream sessions

- [ ] 3.1 Write the failing tests in `tests/ai/mcp/test_remote_server_options.py`, and update `tests/ai/mcp/test_mcp_http.py` with an `initialize` and `notifications/initialized` helper, the `Mcp-Session-Id` header, a `data:` line parser, and the tests `own_session`, `event_stream` and `unknown_session` (a session id that the app never gave gets HTTP 404, and a new `initialize` works).
  - Verification: `$ uv run pytest -q -n 4 tests/ai/mcp/test_remote_server_options.py tests/ai/mcp/test_mcp_http.py`
- [ ] 3.2 Set `json_response=False` and `stateless_http=False` at `src/devops_cli/ai/mcp/remote.py:213-214`, and change the `build_http_app` docstring to the per-client session and event-stream answer.
  - Verification: `$ uv run pytest -q -n 4 tests/ai/mcp/test_remote_server_options.py tests/ai/mcp/test_mcp_http.py`

## 4. MCP stdio runner seam

- [ ] 4.1 Write the failing tests in `tests/commands/test_mcp_serve_stdio_and_sse.py`: install a fake runner, name the stdio test `fake_runner`, and remove every `patch("fastmcp.FastMCP.run")` call from the module.
  - Verification: `$ uv run pytest -q -n 4 tests/commands/test_mcp_serve_stdio_and_sse.py`
- [ ] 4.2 Add `FastMCPRunner`, `RealFastMCPRunner`, `get_fastmcp_runner`, `install_fastmcp_runner` and `remove_fastmcp_runner` to `src/devops_cli/ai/mcp/server.py`; start the stdio and SSE transports through it; add `remove_fastmcp_runner` to the `devops_cli.ai.mcp.server` reset tuple in `tests/conftest.py`.
  - Verification: `$ uv run pytest -q -n 4 tests/commands/test_mcp_serve_stdio_and_sse.py`

## 5. Documents

- [ ] 5.1 Update the MCP server section of `docs/CLUSTER.md` and the comment at `k8s/devops/mcp-server/deployment.yaml:16`: replace "The server keeps no state" and "each endpoint is stateless" with a session in the memory of each pod, a session that a rollout ends (the client gets HTTP 404 and sends `initialize` again), an event-stream answer, and a stopped call that stops its child and frees its slot. Say that only a call in flight survives a rollout, and that a later call of a long job, or a call after an idle time of 1800 s, gets HTTP 404 until its client sends `initialize` again; name the stage and implement jobs (`RoadmapMcpToolset`) as such clients, with follow-up issue #9833 for their retry. Keep the reason for the rolling update: a running call keeps its pod until it ends.
  - Verification: `$ ! grep -rn "keeps no state\|is stateless" docs/CLUSTER.md k8s/devops/mcp-server/deployment.yaml && grep -n "HTTP 404" docs/CLUSTER.md` (fails before the edit) and `$ uv run devops docs check`
- [ ] 5.2 Make the live spec and the delta agree: `openspec/specs/mcp-dispatch/spec.md` says "so each of two children that start at once gets one core" (owner item of #9787, from reviews of #9825), and the post-release scenarios of `mcp-dispatch`, `mcp-role-server` and `k8s-logs` open a session first, as the delta files say.
  - Verification: `$ uv run devops openspec validate 9787-stop-the-tool-child-when-the --strict`

## Workflow follow-up

- Pending an agent: after the release, set `ctx=$(uv run devops config get k8s.context)` and `tok=$(uv run keyring get devops-cli mcp_token)`, start `kubectl --context "$ctx" -n devops port-forward svc/mcp-server 18001:8001 &`, and send JSON-RPC requests to `/planning/mcp` with curl. Send `initialize`, keep the `Mcp-Session-Id` header, start a `gh_issue_triage` call with `timeout 5` so the client stops the call, then send a `gh_issue_view` call and read `jq .result.isError`; stop the port-forward. In the same comment on #9787, post the HTTP status, the `isError` value and the duration of the `gh_issue_view` call, and the count from `kubectl --context "$ctx" -n devops logs deployment/mcp-server --since=1h | grep -c "Created new transport"`. Limit: the `gh_issue_view` call is HTTP 200 with `isError` false in less than 5 s, the commands print no token, and a session count that grows without bound gets a follow-up issue for a shorter session idle timeout.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
