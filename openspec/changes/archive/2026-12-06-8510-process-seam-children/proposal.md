# Proposal: #8510

## Why
Three source sites start a child outside the process seam. They are the kubectl calls of `gateway_tune`, the syntax checkers of `template_sweep` and the detached bootstrap of `devcontainer`. ADR 0056 records the seam, and ADR 0051 records the pre-commit rule against a bypass. No check stops a new bypass today.

The seam also sends `killpg` to the group of a pid that does not lead that group. So a stop of a grandchild ends its leader.

A port-forward or tunnel record reads /proc outside the seam. A separate call sends the signal after the check. A pid that the kernel reuses between the two calls then gets the signal.

The state-file lock is a hand-written `fcntl.flock` wrapper that waits on itself in a nested take. The gh token lookup has a hand-written retry loop. ADR 0051 rejects both.

## What Changes
- `terminate_process_group` refuses pid 1 and below, the pid of the caller and the group of the caller. It calls `killpg` only for a pid that leads its group. It calls `kill` for each other pid.
- With `start_ticks`, one pidfd binds the start-time check to the signal. Where `os.pidfd_open` fails or does not exist, the runner checks the start time and then signals.
- `ProcessRunner` gains `process_start_ticks` and `process_is_running`. The port-forward and tunnel records use them, and so do the stops of both. `ProcessFake` answers both for the children that it handed out and never signals a real process.
- `state_file_lock` uses `filelock.FileLock`. A nested take in one thread fails at once.
- The gh token lookup and the kubectl retry of `gateway_tune` use tenacity.
- `gateway_tune`, `template_sweep` and `devcontainer` start their children through `run_subprocess` and `spawn_detached`. `spawn_detached` takes `cwd` and a `log` file.
- The forward of `forward_service` ends with `terminate`, `wait` and `kill`.
- The ast-grep rule `process-seam-subprocess` fails a new child start outside `core/process.py`.
- The rule `process-killpg-guarded` drops the name `_terminate_process_group_os`, which this change deletes. The name `_terminate_process_group_async` stays in the code, and it calls no `os.killpg`.

## Code that the change deletes
- The body of the `fcntl.flock` wrapper in `state_file_lock` of `k8s/port_forward_daemon.py`.
- `process_start_ticks`, `process_is_running` and `_PROC_ROOT` of `k8s/port_forward_daemon.py`. They move into the runner.
- `_terminate_process_group` of `k8s/port_forward_daemon.py`.
- `_terminate_process_group_os` and the `os_module` argument of `terminate_process_group` in `core/process.py`.
- The retry loop of `_lookup_github_token`, with its `max(1, ...)` guard and its closing return.
- The retry loop of `_kubectl` in `ai/gateway_tune.py`, and the `ast-grep-ignore` comment of `_wait_for_running`.
- The `.encode` and `.decode` calls of `_run_cmd_checker` in `ai/review/template_sweep.py`.
- The fixture `isolate_proc_root` and the fake proc directory of `_hermetic_floor_dir` in `tests/conftest.py`.
- The tests of `terminate_process_group` with mocked `os` calls in `tests/core/test_process.py`.
- The real stand-in child of `tests/k8s/test_k8s_tunnel.py`.

## Capabilities
- `subprocess-environment`: the signal rules, the start time and liveness methods, the detached start, the checkers of the template sweep and the rule.
- `k8s-api-tunnel`: the stop with the start time, the record liveness and the state lock.
- `gateway-tuning`: kubectl through the seam.
- `k8s-probe`: the stop of the forward.

## Impact
- The kubectl calls of `devops ai gateway tune` get the isolated environment. An exec credential plugin that needs a token variable fails. The in-cluster fallback of kubectl is gone.
- The syntax checkers of the template sweep get the isolated environment.
- A stop of a pid that does not lead its group no longer signals the leader of that group.
- A nested take of the state-file lock in one thread raises `RuntimeError`.
- The tenacity import runs on the first gh token lookup, not at start-up.

The change fits one pull request.

## Feasibility
The base was checked on the branch. #8401 and #8410 are merged. `spawn_attached` exists (#8514), and `service_probe` starts its forward through it. `filelock` is in `uv.lock` but not in `[project].dependencies`.

The ast-grep rule finds exactly the three source sites on the base. A scan of the new tree reports 0 hits. The group flag of the pidfd needs Linux 6.9. An older kernel answers EINVAL, and the design covers that case.

## Existing Tool Considered
The stdlib calls `os.pidfd_open` and `signal.pidfd_send_signal`, filelock, tenacity and ast-grep cover each need. The project seam is the only tool for the children. This change builds no new library.
