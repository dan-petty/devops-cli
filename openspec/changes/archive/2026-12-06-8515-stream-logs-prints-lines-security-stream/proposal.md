# Proposal: #8515

## Why

`devops k8s stream-logs` prints no log line, and `devops k8s security-stream` reports a window that it did not read (#8515).
`src/devops_cli/k8s/logs.py:73` calls `run_subprocess(cmd, check=False)`, whose `capture_output` is `True` by default (`src/devops_cli/core/process.py:1477`), and line 74 returns only the exit code, so the lines and the errors of stern or kubectl reach nobody.
With `--follow`, the 1,800 s default of `run_subprocess` (`src/devops_cli/config/defaults.py:416`) stops the follower after 30 minutes, and no code in `src/devops_cli/k8s/logs.py` catches the `TimeoutExpired`: the handler at `src/devops_cli/main.py:323-347` reports it as an unexpected error of the command.
`devops k8s security-stream --follow` takes the subprocess timeout as its window (`src/devops_cli/k8s/security_stream.py:244-248`) and returns the partial output of the `TimeoutExpired` as a result (`src/devops_cli/k8s/security_stream.py:251-260`), so a failed read looks like a window that held alerts, and a read without `--follow` that passes `duration + 5` s does the same.
The two commands also build their argv twice: `src/devops_cli/k8s/logs.py:50-71` copies `src/devops_cli/k8s/cluster_plans.py:146-183`, and `src/devops_cli/k8s/security_stream.py:157-163` copies `src/devops_cli/k8s/cluster_plans.py:186-202`.
The change comes after the tree stop of #8401, which made `run_subprocess` stop each child through `_run_child` (`src/devops_cli/core/process.py:726-743`).

## What Changes

- `devops k8s stream-logs` runs stern or kubectl with `capture_output=False`, so the tool owns the terminal and its lines, its colors and its errors reach the user. The command returns the exit code of the tool.
- One function, `stream_logs_argv`, builds the argv of stream-logs for the live run and for the `--dry-run` plan. `stream_multi_pod_logs` and `plan_k8s_stream_logs` call it, and the plan takes its method from `argv[0]`.
- `stream-logs --follow` stops after 8 hours, not after 1,800 s, and the stop raises `KubernetesLoggingError` with the limit in its message. The wrapper of the CLI prints that message and exits 1.
- One function, `security_stream_argv`, builds the argv of security-stream for the live read and for the `--dry-run` plan. It replaces `_build_kubectl_command` and the copy in `plan_k8s_security_stream`.
- `security-stream --follow` waits `--duration` seconds with `devops_cli.core.clock.sleep`, then reads the window once with `kubectl logs --since=<duration + 20>s --tail=-1` and no `-f`. The kubelet takes the window from the Falco log file, so the report holds the lines of the window and not the last `--tail` lines from before it.
- **BREAKING**: `security-stream --duration` applies only with `--follow`. Without `--follow` the command reads the last `--tail` lines at once.
- **BREAKING**: each security read stops at 20 s, with and without `--follow`, and a read that passes the bound raises `KubernetesLoggingError`; the CLI prints the message and exits 1. A read no longer returns a result from a `TimeoutExpired`.
- **BREAKING**: the MCP tool `k8s_security_stream` refuses a `duration` above 30 s before the command runs, because 30 s of wait plus the 20 s read stays under its 60 s tool budget.
- The help of both commands names the new limits: the 8 hour stop of `--follow`, and that `--duration` applies only with `--follow` and `--tail` only without it. The generated `docs/commands/k8s.md`, `docs/MCP_TOOLS.md` and the MCP tool listing snapshot follow the help.

The change carries a spec delta because the two commands, their options, their messages and the MCP tool are behavior that a consumer observes.

The change fits one pull request.

## Capabilities

### New Capabilities

- `k8s-security-stream`: the Falco runtime security window that `devops k8s security-stream` and the MCP tool `k8s_security_stream` read, its argv, its wait, its read bound and its refusals.

### Modified Capabilities

- `k8s-logs`: five ADDED requirements for `devops k8s stream-logs`: the tool owns the terminal, one argv builder serves the run and the plan, the fallback message names stern, the follow stream stops at 8 hours, and a stop is a logging error that exits 1.

## Impact

- `src/devops_cli/k8s/logs.py`: a new `stream_logs_argv`, a new `_FOLLOW_TIMEOUT_SECONDS`, the pass-through call and the catch of `TimeoutExpired`.
- `src/devops_cli/k8s/security_stream.py`: a new `security_stream_argv` with `_READ_TIMEOUT_SECONDS` and `_SINCE_MARGIN_SECONDS`, the wait through `devops_cli.core.clock`, the bounded read and the new `except` block. `_build_kubectl_command` and `import time` go.
- `src/devops_cli/k8s/cluster_plans.py`: `plan_k8s_stream_logs` and `plan_k8s_security_stream` call the two builders, and `plan_k8s_security_stream` takes the `duration` of the window.
- `src/devops_cli/commands/k8s/diagnostics.py`: the `security-stream` dry-run plan passes `duration`, and the two commands use the new help fields.
- `src/devops_cli/lang/en/help.py`: `follow_logs` states the 8 hour stop, and new `security_follow` and `security_tail` fields serve security-stream. `security_duration` states the `--follow` condition.
- `src/devops_cli/ai/mcp/generator.py`: a `bounds` entry on `("k8s", "security-stream")` for `duration`.
- `tests/k8s/test_k8s_logs_diff_chaos.py`, `tests/k8s/test_k8s_security_stream.py`, `tests/commands/test_k8s_dry_run.py`, `tests/ai/mcp/test_mcp_argument_refusal.py` and the MCP tool listing snapshot.
- `docs/commands/k8s.md` and `docs/MCP_TOOLS.md` are generated again.
- No setting, model, manifest, workflow, dependency or tool version changes. The change adds no dependency.

## Feasibility

- The premise holds on the tree of this branch, with Python 3.14 and kubectl v1.37.3. `uv run pytest -n 4 tests/k8s/test_k8s_security_stream.py tests/k8s/test_k8s_logs_diff_chaos.py tests/commands/test_k8s_dry_run.py` passes 56 tests, and `uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_listing.py tests/ai/mcp/test_mcp_argument_refusal.py` passes 31 tests with 1 snapshot.
- The capture is real: `run_subprocess` declares `capture_output: bool = True` (`src/devops_cli/core/process.py:1477`), `_run_child` gives stdout and stderr a pipe when it is set (`src/devops_cli/core/process.py:741-742`), and `src/devops_cli/k8s/logs.py:73-74` keeps no output.
- The uncaught stop is real: `_stop_tree` sends SIGTERM, waits `DEFAULT_SHELL_STOP_GRACE_SECONDS` (3.0, `src/devops_cli/config/defaults.py:1352`) and sends SIGKILL (`src/devops_cli/core/process.py:774-807`), and the handler at `src/devops_cli/main.py:323-347` turns the raised `TimeoutExpired` into an `UnexpectedError` with a traceback.
- The passthrough keeps the terminal: `_run_child` starts a child with `start_new_session=own_session`, and `own_session` is `pin is not None and pin.session` (`src/devops_cli/core/process.py:1263`), so only a child with the GitHub session token leaves the foreground process group. stern and kubectl get no token.
- kubectl v1.37.3 states the tail rule of the issue: `kubectl logs --help` prints `--tail=-1: Lines of recent log file to display. Defaults to -1 with no selector, showing all log lines otherwise 10, if a selector is provided.` An explicit `--tail=-1` therefore removes the 10 line default of a selector, which is the argument that the issue gives from kubectl `ToLogOptions`.
- `kubectl logs --help` also states `--since=0s: Only return logs newer than a relative duration like 5s, 2m, or 3h.` The relative form is what keeps the `--dry-run` plan the same at each run.
- A `KubernetesLoggingError` that leaves `k8s stream-logs` needs no catch in the command: a probe of this branch with the helper replaced by a raise gave `exit: 1` and the printed message `✗ stream-logs stopped after 28800 s`. The wrapper at `src/devops_cli/main.py:323-347` prints the message of a `DevOpsCLIError` and exits with its code, as CONTRIBUTING.md:33 requires.
- The MCP bound is missing today: the published schema of `k8s_security_stream` gives `duration` the bounds `minimum 1` and `maximum 3600`, and a client call with `{"duration": 4000}` answers a first entry that names the parameter `duration` with the kind `OUT_OF_RANGE`, through `tests/support/mcp_client.py`.
- `uv run devops docs generate --check` passes on this branch, so the regenerated documents show only the change of the help.
- Not confirmed: the timing of the kubelet window against a live cluster, the rotation of the Falco log file during a window, and the order in which kubectl reads the pods of a selector. These are the behavior of kubectl and of the kubelet that the issue cites, and no offline test can reach them.

## Existing Tool Considered

stern and kubectl stay the tools that stream the lines and read the window, and the change adds no dependency.
`run_subprocess(capture_output=False)` is the interface that already gives the terminal to a child: `src/devops_cli/commands/k8s/cluster_context.py:386-392` reads the pod log stream of the Kubernetes API in the same way for `k8s logs --follow`.
kubectl `--since` bounds the window inside the log file, so the command needs no follower, no timer and no parse of a partial stream.
A log streamer of the project's own would cost many times the two argv builders: a reader of the stern output format, a window over the log file of each pod through the Kubernetes API, a reconnection path and its tests, about 400 lines in place of about 40, which is about 60,000 tokens and 2 hours to build and to keep, and the change adds no dependency.
The change deletes internal code: `_build_kubectl_command` in `src/devops_cli/k8s/security_stream.py:157-163`, the copied argv build of `src/devops_cli/k8s/logs.py:50-71` and the copied argv build of `src/devops_cli/k8s/cluster_plans.py:169-183`, and the graceful partial result of `src/devops_cli/k8s/security_stream.py:251-260`.
