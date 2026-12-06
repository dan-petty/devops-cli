# Tasks

## 1. stream-logs gives the terminal to its tool

Kind: behavior. Reads: `src/devops_cli/k8s/logs.py`, `src/devops_cli/k8s/cluster_plans.py`, `src/devops_cli/config/commands.py`, `tests/k8s/test_k8s_logs_diff_chaos.py`, `tests/commands/test_k8s_dry_run.py`, `tests/support/fakes/process.py`. Changes: `tests/k8s/test_k8s_logs_diff_chaos.py`, `src/devops_cli/k8s/logs.py`, `src/devops_cli/k8s/cluster_plans.py`.

- [x] 1.1 In `tests/k8s/test_k8s_logs_diff_chaos.py`, write the failing tests: `stream_multi_pod_logs` records a `ProcessCall` whose `capture_output` is `False` and whose timeout is `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`; `plan_k8s_stream_logs` and `stream_multi_pod_logs` give the same argv for the same values with stern on `PATH` and with no stern on `PATH`, and the plan method is `stern` or `kubectl`; the run with no stern on `PATH` prints a line that names stern. `tests/commands/test_k8s_dry_run.py:151-176` keeps its assertion that the plan method is `stern` and `kubectl`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_logs_diff_chaos.py tests/commands/test_k8s_dry_run.py`
- [x] 1.2 Add `stream_logs_argv(pod_query, namespace, container, tail, follow) -> list[str]` to `src/devops_cli/k8s/logs.py`. It holds the argv build of `src/devops_cli/k8s/logs.py:50-71` and prints nothing. `stream_multi_pod_logs` calls it and prints the fallback message when `argv[0] != BIN_STERN`. `plan_k8s_stream_logs` in `src/devops_cli/k8s/cluster_plans.py` calls it and takes its `method` from `argv[0]`, so the plan of a dry run does not change.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_logs_diff_chaos.py tests/commands/test_k8s_dry_run.py`
- [x] 1.3 Change the call at `src/devops_cli/k8s/logs.py:73` to `run_subprocess(argv, check=False, capture_output=False)`, and add no `process_group` and no `start_new_session`: `_run_child` gives a session only to a child with the GitHub session token (`src/devops_cli/core/process.py:1263`), and a follower outside the foreground group gets no SIGINT from Ctrl+C.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_logs_diff_chaos.py tests/commands/test_k8s_dry_run.py`

## 2. stream-logs stops at 8 hours with an error

Kind: behavior. Reads: `src/devops_cli/k8s/logs.py`, `src/devops_cli/exceptions/k8s.py`, `src/devops_cli/main.py`, `src/devops_cli/config/defaults.py`, `tests/k8s/test_k8s_logs_diff_chaos.py`. Changes: `tests/k8s/test_k8s_logs_diff_chaos.py`, `src/devops_cli/k8s/logs.py`.

- [x] 2.1 Write the failing tests: with `follow=True` the call timeout is `_FOLLOW_TIMEOUT_SECONDS` and its value is 28800.0; a `ProcessAnswer` with `side_effect=subprocess.TimeoutExpired(...)` raises `KubernetesLoggingError` whose message holds `28800`, and no `TimeoutExpired` leaves the function; with the `cli` fixture, `k8s stream-logs test-app --follow` that gets that `TimeoutExpired` exits 1 and its output holds the message.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_logs_diff_chaos.py`
- [x] 2.2 Add `_FOLLOW_TIMEOUT_SECONDS: Final = 8 * 3600.0` to `src/devops_cli/k8s/logs.py` with a comment that names the reason of the bound. Pass it to the call when `follow` is true, and `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS` otherwise. Catch `subprocess.TimeoutExpired` and raise `KubernetesLoggingError` from it, with the limit in seconds in the message. Add no catch of `KubernetesLoggingError` to `stream_logs_cmd`: the wrapper at `src/devops_cli/main.py:323-347` prints the message and exits with the code of the error (CONTRIBUTING.md:33).
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_logs_diff_chaos.py`

## 3. One builder gives the argv of security-stream to the read and to the plan

Kind: behavior. Reads: `src/devops_cli/k8s/security_stream.py`, `src/devops_cli/k8s/cluster_plans.py`, `src/devops_cli/commands/k8s/diagnostics.py`, `src/devops_cli/config/defaults.py`, `tests/k8s/test_k8s_security_stream.py`, `tests/commands/test_k8s_dry_run.py`. Changes: `tests/k8s/test_k8s_security_stream.py`, `tests/commands/test_k8s_dry_run.py`, `src/devops_cli/k8s/security_stream.py`, `src/devops_cli/k8s/cluster_plans.py`, `src/devops_cli/commands/k8s/diagnostics.py`.

- [x] 3.1 In `tests/k8s/test_k8s_security_stream.py`, write the failing tests of `security_stream_argv`: with `follow=True` and `duration=30` it holds `--since=50s` and `--tail=-1` and no `-f`; with `follow=False` and `tail=50` it holds `--tail` and `50`, no `--since` and no `-f`. In `tests/commands/test_k8s_dry_run.py`, change `test_plan_k8s_security_stream_follow` (line 179) to assert `--since=50s` and `--tail=-1` and no `-f` for `duration=30`, and add the test that the plan and the read give the same argv.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_security_stream.py tests/commands/test_k8s_dry_run.py`
- [x] 3.2 Replace `_build_kubectl_command` in `src/devops_cli/k8s/security_stream.py` with `security_stream_argv(namespace, label, tail, follow, duration) -> list[str]`, and add `_READ_TIMEOUT_SECONDS: Final = 20` and `_SINCE_MARGIN_SECONDS: Final = _READ_TIMEOUT_SECONDS` with a comment that names the reason of the margin. Use integers, so that `--since` takes whole seconds. `plan_k8s_security_stream` in `src/devops_cli/k8s/cluster_plans.py` calls it, takes a `duration` with `DEFAULT_SECURITY_STREAM_DURATION_SECONDS` as its default, and `src/devops_cli/commands/k8s/diagnostics.py:410-415` passes `duration` to the plan.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_security_stream.py tests/commands/test_k8s_dry_run.py && ! git grep -n "_build_kubectl_command" src/ tests/`

## 4. security-stream waits the window and reads it once

Kind: behavior. Reads: `src/devops_cli/k8s/security_stream.py`, `src/devops_cli/k8s/chaos.py`, `src/devops_cli/core/clock.py`, `tests/k8s/test_k8s_security_stream.py`, `tests/support/fakes/clock.py`, `tests/conftest.py`. Changes: `tests/k8s/test_k8s_security_stream.py`, `src/devops_cli/k8s/security_stream.py`.

- [x] 4.1 Write the failing tests with the `clock` fixture: with `follow=True` and `duration_seconds=10`, `ClockFake.waits` is `[10]`, the process fake gets one call, and its timeout is `_READ_TIMEOUT_SECONDS`; with `follow=False`, `ClockFake.waits` is empty and the timeout is also `_READ_TIMEOUT_SECONDS`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_security_stream.py`
- [x] 4.2 In `stream_security_events`, wait `request.duration_seconds` with `clock.sleep` when `follow` is true, then read once with `run_subprocess(security_stream_argv(...), timeout=_READ_TIMEOUT_SECONDS)`. Import `from devops_cli.core import clock`, replace the two `time.monotonic()` reads at `src/devops_cli/k8s/security_stream.py:207` and line 225 with `clock.monotonic()`, and drop `import time`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_security_stream.py`

## 5. A security read that passes its bound is an error

Kind: behavior. Reads: `src/devops_cli/k8s/security_stream.py`, `src/devops_cli/commands/k8s/diagnostics.py`, `tests/k8s/test_k8s_security_stream.py`. Changes: `tests/k8s/test_k8s_security_stream.py`, `src/devops_cli/k8s/security_stream.py`.

- [x] 5.1 Turn `test_stream_security_events_timeout_graceful` (`tests/k8s/test_k8s_security_stream.py:179-197`) into a regression guard against the swallow: parametrize it over `follow`, add the `clock` fixture, and assert that a `ProcessAnswer` with `side_effect=subprocess.TimeoutExpired(...)` and partial output raises `KubernetesLoggingError` and returns no `SecurityStreamResult`. Add the test with the `cli` fixture that `k8s security-stream` exits 1 and prints the message when the read raises that error, in the form of `test_security_stream_cli_failure_exit` (line 289). The test fails on the tree of this task.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_security_stream.py`
- [x] 5.2 Replace the `except subprocess.TimeoutExpired` block of `src/devops_cli/k8s/security_stream.py:251-260` with a block that raises `KubernetesLoggingError` from the `TimeoutExpired`, with the bound in seconds in the message. Remove the `stream.timed_out_gracefully` span attribute and the partial parse of `exc.stdout`. The catch of `src/devops_cli/commands/k8s/diagnostics.py:432-436` prints the error and exits 1, and it does not change.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_security_stream.py && ! git grep -n "timed_out_gracefully" src/ tests/`

## 6. The MCP tool bounds the duration of security-stream

Kind: behavior. Reads: `src/devops_cli/ai/mcp/generator.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/config/defaults.py`, `tests/ai/mcp/test_mcp_argument_refusal.py`, `tests/support/mcp_client.py`. Changes: `tests/ai/mcp/test_mcp_argument_refusal.py`, `src/devops_cli/ai/mcp/generator.py`.

- [x] 6.1 Add `("k8s_security_stream", {"duration": 31}, "duration", "OUT_OF_RANGE")` to the parametrize of `test_each_violation_is_numbered_with_its_parameter_and_kind` in `tests/ai/mcp/test_mcp_argument_refusal.py`, which calls the tool through `tests/support/mcp_client.py` with the `handler_runner` fixture. Do not call `k8s_security_stream(duration=31)` in `test_fastmcp_k8s_security_stream_validation` (line 240): a direct Python call does not check the bound of the field, and without `simulate` it runs the CLI. The test fails on the tree of this task.
  - Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_argument_refusal.py`
- [x] 6.2 Add `"bounds": {"duration": {"ge": 1, "le": 30}}` to the `("k8s", "security-stream")` entry of `_PATH_PARAM_RESTRICTIONS` in `src/devops_cli/ai/mcp/generator.py:271-287`, with a comment that gives the sum: 30 s of wait plus the 20 s read bound stays under the 60 s budget of the row in `CONST_MCP_EXPOSURE_TABLE`. The bounds of the CLI option stay 1 to 3600.
  - Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_argument_refusal.py tests/ai/mcp/test_mcp_tool_schemas.py`

## 7. The help and the generated documents

Kind: documents. Reads: `src/devops_cli/lang/en/help.py`, `src/devops_cli/commands/k8s/diagnostics.py`, `docs/commands/k8s.md`, `docs/MCP_TOOLS.md`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`. Changes: `src/devops_cli/lang/en/help.py`, `src/devops_cli/commands/k8s/diagnostics.py`, `docs/commands/k8s.md`, `docs/MCP_TOOLS.md`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`.

- [x] 7.1 Change `HELP.k8s.follow_logs` (`src/devops_cli/lang/en/help.py:572`) to state that stream-logs streams until Ctrl+C or until the tool exits, and that the stream stops after 8 hours with an error. Change `security_duration` (line 581) to state that the duration applies only with `--follow`, and add `security_follow` and `security_tail` for the wait and the window and the condition of `--tail`. Wire `security_follow` and `security_tail` at `src/devops_cli/commands/k8s/diagnostics.py:377` and line 382.
  - Verification: `$ uv run devops k8s stream-logs --help && uv run devops k8s security-stream --help`
- [x] 7.2 Regenerate the documents and the tool listing snapshot with `uv run devops docs generate` and `uv run pytest tests/ai/mcp/test_mcp_tool_listing.py --snapshot-update`, and read the diff of each generated file.
  - Verification: `$ uv run devops docs generate --check && uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_listing.py`

## 8. The gate of the repository

Kind: other. Reads: `CONTRIBUTING.md`, `Makefile`. Changes: none.

- [x] 8.1 Run the checks of the changed files and correct each finding.
  - Verification: `$ uv run pre-commit run --files src/devops_cli/k8s/logs.py src/devops_cli/k8s/security_stream.py src/devops_cli/k8s/cluster_plans.py src/devops_cli/commands/k8s/diagnostics.py src/devops_cli/lang/en/help.py src/devops_cli/ai/mcp/generator.py tests/k8s/test_k8s_logs_diff_chaos.py tests/k8s/test_k8s_security_stream.py tests/commands/test_k8s_dry_run.py tests/ai/mcp/test_mcp_argument_refusal.py tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json docs/commands/k8s.md docs/MCP_TOOLS.md && uv run devops docs check`
- [x] 8.2 Run the tests of the two commands and of the MCP tools together, and the documentation check.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_security_stream.py tests/k8s/test_k8s_logs_diff_chaos.py tests/commands/test_k8s_dry_run.py tests/ai/mcp -q && uv run devops docs generate --check`

## Workflow follow-up

- Pending an agent: after the merge, run `timeout 15s uv run devops k8s stream-logs <pod-query> --follow` against the homelab cluster, and post in one comment on #8515 that the log lines of the pods appear in the output and that the command stopped at the 15 s of `timeout` with no traceback. Run `uv run devops k8s security-stream --follow --duration 10` and post in the same comment that the report holds only the alerts of the window and no alert older than it.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
