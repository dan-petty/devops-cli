# Proposal: #8510

## Why
Three source sites start a child outside the one process seam of ADR 0007: the kubectl calls of `gateway_tune`, the syntax checkers of `template_sweep` and the detached bootstrap of `devcontainer`. No check stops a new bypass. The seam also sends `killpg` to the group of a pid that does not lead that group, so a stop of a grandchild ends its leader. A port-forward or tunnel record reads /proc outside the seam, and a separate call sends the signal after the check, so a pid that the kernel reuses between the two calls gets the signal. The state-file lock is a hand-written `fcntl.flock` wrapper that waits on itself in a nested take, and the gh token lookup has a hand-written retry loop.

## What Changes
- `terminate_process_group` refuses pid 1 and below, the pid of the caller and the group of the caller. It calls `killpg` only for a pid that leads its group and `kill` for each other pid. With `start_ticks`, one pidfd binds the start-time check to the signal.
- `ProcessRunner` gains `process_start_ticks` and `process_is_running`. The port-forward and tunnel records, and the stops of both, use them. `ProcessFake` answers both for the children that it handed out and never signals a real process.
- `state_file_lock` uses `filelock.FileLock`: a nested take in one thread fails at once.
- The gh token lookup and the kubectl retry of `gateway_tune` use tenacity.
- `gateway_tune`, `template_sweep` and `devcontainer` start their children through `run_subprocess` and `spawn_detached`. `spawn_detached` takes `cwd` and a `log` file.
- The forward of `forward_service` ends with `terminate`, `wait` and `kill`.
- The ast-grep rule `process-seam-subprocess` fails a new child start outside `core/process.py`. The rule `process-killpg-guarded` drops two names that no longer exist.

## Capabilities
- `subprocess-environment`: the signal rules, the start time and liveness methods, the detached start and the rule.
- `k8s-api-tunnel`: the stop with the start time, the record liveness and the state lock.
- `gateway-tuning`: kubectl through the seam, with tenacity.
- `k8s-probe`: the stop of the forward.

## Impact
- The kubectl calls of `devops ai gateway tune` get the isolated environment, so an exec credential plugin that needs a token variable fails, and the in-cluster fallback of kubectl is gone.
- The syntax checkers of the template sweep get the isolated environment.
- A stop of a pid in a foreign group that does not lead it no longer signals the leader of that group.
- A nested take of the state-file lock in one thread raises `RuntimeError`.
- The tenacity import runs on the first gh token lookup, not at start-up.

## Feasibility
Checked on the branch: #8401 and #8410 merged, `spawn_attached` exists (#8514), `service_probe` starts its forward through it, and `filelock` is in `uv.lock` but not in `[project].dependencies`. The ast-grep rule finds exactly the three source sites on the base. The pidfd group flag (Linux 6.9 and later) and its EINVAL fallback are in the design.

## Existing Tool Considered
Stdlib `os.pidfd_open` and `signal.pidfd_send_signal`, filelock, tenacity and ast-grep cover each need. The project seam is the only tool for the children. No new library is built.
