# Design

## Context

`proposal.md` gives the problem and the evidence of this branch. The change touches two commands and their dry-run plans:

- `src/devops_cli/k8s/logs.py:19-74` builds the argv of `devops k8s stream-logs` at lines 50-71, runs it at line 73 with the default `capture_output=True` of `run_subprocess` (`src/devops_cli/core/process.py:1477`), and returns only the exit code at line 74.
- `src/devops_cli/k8s/cluster_plans.py:146-183` builds the same argv again for the plan, and the plan method is `stern` or `kubectl`.
- `src/devops_cli/k8s/security_stream.py:157-163` builds the argv of `devops k8s security-stream`; `src/devops_cli/k8s/cluster_plans.py:186-202` builds it again. `stream_security_events` uses the subprocess timeout as the window (`src/devops_cli/k8s/security_stream.py:243-248`) and returns the partial output of a `TimeoutExpired` as a result (`src/devops_cli/k8s/security_stream.py:251-260`).
- `src/devops_cli/commands/k8s/diagnostics.py:188-189` exits with the code of the stream, and `src/devops_cli/commands/k8s/diagnostics.py:432-436` catches a `KubernetesLoggingError` of the security read, prints it and exits 1.
- The MCP tool `k8s_security_stream` publishes `duration` with the bounds 1 and 3600, which it takes from the option (`src/devops_cli/ai/mcp/generator.py:429-434`). Its row in `CONST_MCP_EXPOSURE_TABLE` gives the call a 60 s budget (`src/devops_cli/config/constants.py:398`).

## Goals / Non-Goals

**Goals:**

- `devops k8s stream-logs` shows the lines and the errors of stern or kubectl.
- One function builds each argv, for the run and for the plan.
- `stream-logs --follow` runs until Ctrl+C or until the tool exits, and its limit is 8 hours. The limit is an error, not an uncaught exception.
- `security-stream --follow` waits the window, then reads the lines of the window from the Falco log file, and a read that passes its bound is an error.
- The MCP tool cannot hold a call past its 60 s budget.
- Every scenario is asserted offline with the process fake, the `clock` fake and the MCP client. The change adds no seam.

**Non-Goals:**

- No change to the Falco DaemonSet, the label selector, the severity filter or the parse of an alert.
- No change to the CLI bounds of `--duration` (1 to 3600) or of `--tail` (1 to 10000).
- No follower of the project's own, and no dependency.
- No change to `k8s logs --follow`, which already reads the pod log stream of the API.

## Decisions

- **The tool owns the terminal: `run_subprocess(argv, check=False, capture_output=False, ...)`.** `_run_child` gives stdout and stderr a pipe only when `capture_output` is set (`src/devops_cli/core/process.py:741-742`), so a false value leaves both on the terminal of the user. `src/devops_cli/commands/k8s/cluster_context.py:386-392` reads the pod log stream of the API in the same way for `k8s logs --follow`. The command returns the exit code of the tool and prints no line of its own.
- **The follower stays in the foreground process group.** `_run_child` starts a child with `start_new_session=own_session`, and `own_session` is `pin is not None and pin.session` (`src/devops_cli/core/process.py:1263`): only a child that gets the GitHub session token leaves the group. stern and kubectl get no token, so the change adds no `process_group` and no `start_new_session`. A child in a session of its own gets no SIGINT from Ctrl+C, and `stty tostop` stops it at its first output.
- **`_FOLLOW_TIMEOUT_SECONDS: Final = 8 * 3600.0` in `src/devops_cli/k8s/logs.py`.** One module reads it, so CONTRIBUTING.md:254 keeps the constant in that module. 8 hours is one working day, the bound that `_SERVE_TIMEOUT_SECONDS` of `src/devops_cli/docs/site.py:75` uses for the preview server; the change does not import that private constant of another module.
- **`stream_logs_argv` decides stern or kubectl, and `stream_multi_pod_logs` prints the fallback message.** The argv of stern starts with `BIN_STERN` (`src/devops_cli/config/commands.py:52`) and the argv of kubectl starts with `BIN_KUBECTL` (`src/devops_cli/config/commands.py:37`), so `argv[0]` gives the method of the plan, which `tests/commands/test_k8s_dry_run.py:151-176` already asserts as `stern` and `kubectl`. The run prints the message that stern is not on `PATH` when `argv[0]` is not `BIN_STERN`, and the plan prints nothing.
- **A `TimeoutExpired` of the follower becomes a `KubernetesLoggingError`, and the command lets it out.** A probe of this branch with the helper replaced by a raise printed `✗ stream-logs stopped after 28800 s` and exited 1: the wrapper at `src/devops_cli/main.py:323-347` reports each `DevOpsCLIError` with its message and its `exit_code`, as CONTRIBUTING.md:33 requires. So the command needs no catch, and it reports one failure one time. `devops k8s security-stream` keeps its catch at `src/devops_cli/commands/k8s/diagnostics.py:432-436`, because that catch is not part of this change.
- **`security_stream_argv` replaces `_build_kubectl_command` and the copy in the plan, and `plan_k8s_security_stream` takes `duration`.** The command passes the `duration` that it holds to the plan at `src/devops_cli/commands/k8s/diagnostics.py:410-415`, which is the same value that the plan needs for `--since`. The plan takes `DEFAULT_SECURITY_STREAM_DURATION_SECONDS` as its default (`src/devops_cli/config/defaults.py:1248`), which is a code default that `src/devops_cli/models/k8s.py:589` and `src/devops_cli/commands/k8s/diagnostics.py:369` already read outside `config/`.
- **The follow window is `--since=<duration + _SINCE_MARGIN_SECONDS>s` with an explicit `--tail=-1` and no `-f`.** kubectl v1.37.3 states both rules: `--since` returns the lines newer than a relative duration, and `--tail` "Defaults to -1 with no selector, showing all log lines otherwise 10, if a selector is provided". Without `--tail=-1` a selector reads 10 lines of each pod, which is not the window. The kubelet seeks the last `--tail` lines first and then drops the lines older than `--since`, so both arguments are needed.
- **The margin equals the read bound, and `_READ_TIMEOUT_SECONDS` is 20.** Without `-f`, kubectl reads the pods of the selector one after another, and the kubelet computes `--since` when the request of each pod arrives. A pod that kubectl reaches at second 19 of the read gets a window that starts 19 s later than the window of the first pod, and the 20 s margin gives it the whole window. A read that takes longer than the bound is an error, so the margin covers each read that returns a result.
- **`--since` and not `--since-time`.** A time stamp makes the argv of the dry-run plan differ at each run, and it depends on the clock of the host. A relative duration gives the same plan for the same duration.
- **Each read is bounded by `_READ_TIMEOUT_SECONDS`, with and without `follow`, and a `TimeoutExpired` raises `KubernetesLoggingError`.** The result of a partial read is not a window: it holds the tail lines from before the window and it hides a real failure of the read. The `stream.timed_out_gracefully` span attribute goes with the block.
- **The wait goes through `devops_cli.core.clock`.** `src/devops_cli/k8s/chaos.py:11` imports the seam in the same way, `time.sleep` is a banned API (`pyproject.toml:381`), and the test floor refuses a real sleep over 0.25 s (`tests/conftest.py:830`). `src/devops_cli/k8s/security_stream.py:207` and line 225 take their readings from `clock.monotonic()` too, so the elapsed time of a faked wait is the duration of the window.
- **The MCP tool bounds `duration` at 30 s.** The default duration is 30 s (`src/devops_cli/config/defaults.py:1248`), and 30 s of wait plus the 20 s read bound is 50 s, under the 60 s budget of the row in `CONST_MCP_EXPOSURE_TABLE` (`src/devops_cli/config/constants.py:398`). `_build_parameter_field` applies the bound over the bound of the option (`src/devops_cli/ai/mcp/generator.py:435-436`), as `limit` does at line 109. The CLI keeps 1 to 3600 s.
- **The help of each command names its own limit.** `HELP.k8s.follow_logs` and `HELP.k8s.tail_lines` serve both commands today (`src/devops_cli/commands/k8s/diagnostics.py:152`, line 156, line 377 and line 382). `follow_logs` states the 8 hour stop of stream-logs, and the new `security_follow` and `security_tail` state the wait, the window and the condition of each option for security-stream. `security_duration` states that the option applies only with `--follow`.

## Rejected alternatives

- **Keep `-f` and read the partial output of the timeout.** That is the code of `src/devops_cli/k8s/security_stream.py:251-260` today. It cannot tell a window from a failure, and it returns the last `--tail` lines from before the window as alerts: with `--tail 100` the report of a 30 s window can hold 100 lines of the hours before it. The issue asks for the window, and a timeout must be an error.
- **`--since-time` with an RFC3339 stamp of the host clock.** The dry-run plan would differ at each run and would depend on the clock of the host, which makes the plan of `devops k8s security-stream --dry-run` untestable as a value.
- **Keep `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS` for the follow limit.** 1,800 s cuts a session of the operator, and the cut raises an uncaught `TimeoutExpired` that `src/devops_cli/main.py:323-347` reports as an unexpected error with a traceback.
- **Import `_SERVE_TIMEOUT_SECONDS` from `src/devops_cli/docs/site.py:75`.** A private constant of the documentation builder would couple two unrelated commands, and a change of the preview server would move the bound of the log follower.
- **Catch `KubernetesLoggingError` in the stream-logs command and print it, as `src/devops_cli/commands/k8s/diagnostics.py:432-436` does for security-stream.** CONTRIBUTING.md:33 says that a command raises the error and does not report it, and that the wrapper reports each `DevOpsCLIError` and exits with its code. A second catch would report one failure one time in a new place, and the probe of this branch shows that the wrapper already prints the message and exits 1.
- **Bound the MCP duration at 60 s, or not at all.** 60 s of wait plus the 20 s read passes the 60 s budget of `CONST_MCP_EXPOSURE_TABLE` (`src/devops_cli/config/constants.py:398`), so the call would stop at the budget with a timeout of the tool instead of the window. No bound lets a model hold the tool for the 3600 s of the CLI maximum.
- **Keep the two argv builders.** The plan and the run would keep two copies of the same argument list, which is the defect that the issue names: a change of one copy is invisible to the other, and the dry-run plan then shows an argv that the command does not run.

## Risks / Trade-offs

- **A security read of 20 s to 35 s now fails.** Today a read without `--follow` stops at `duration + 5` s (35 s by default) and returns its partial output as a result; a read of 20 s to 35 s returned its full output. After this change it raises `KubernetesLoggingError` and the command exits 1. The bound is a fixed 20 s, and the change adds no option that raises it.
- **The report can hold up to 20 s of lines before the wait.** The margin is the price of the pods that kubectl reaches in turn, and the alternative is a window that misses the lines of the last pod.
- **A rotation of the Falco log inside a window loses the lines before the rotation.** The kubelet does not read a rotated file. A plain read crosses no rotation, so the bound of 20 s keeps this risk small.
- **The MCP tool refuses a window above 30 s.** A model that needs a longer window runs the command instead. The 30 s bound is the default window, so no call that worked before needs a new value.
- **stern colors the lines on a TTY and not in a pipe.** Its `--color` default is `auto`, and the change passes no color option.
- **`k8s stream-logs` writes the lines of its tool to the terminal.** A script that captured the output of the command gets no line on its pipe now: the child holds the terminal. The exit code of the command does not change.

## Migration Plan

None. The change touches no setting, record key, manifest, workflow or stored data, and it needs no migration step. After the release reaches the workstation, `devops k8s stream-logs` shows the lines of its tool and `devops k8s security-stream --follow` reads the window of the Falco log file.
