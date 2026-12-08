# Design

## Decisions
- **Group signal only for group leaders**: `DefaultProcessRunner.terminate_process_group` refuses `pid <= 1`, `os.getpid()`, and `os.getpgrp()`. It calls `os.killpg(pid, sig)` only when `os.getpgid(pid) == pid`, and calls `os.kill(pid, sig)` otherwise so non-leaders in foreign groups and container children under group 1 are handled safely.
- **Race closure via pidfd**: When `start_ticks` is given, open `os.pidfd_open(pid)`, verify `process_is_running(pid, start_ticks)`, and send the signal with `signal.pidfd_send_signal` (`_PIDFD_SIGNAL_PROCESS_GROUP = 4` for leaders, `0` for non-leaders), falling back to `getpgid`/`killpg` on `EINVAL`/`ENOSYS` or platforms without `pidfd_open`.
- **Identity in the seam**: Move `/proc/<pid>/stat` start-tick reading and signal-0 fallback into `DefaultProcessRunner` (`process_start_ticks` and `process_is_running`), expose module wrappers in `core/process.py`, and implement both on `ProcessFake` for handed-out children only (with fake PIDs from `4194304` upward on `RunningForward`). Remove `isolate_proc_root` from `tests/conftest.py` and `tests/invariants/test_hermetic_floor.py`.
- **Reentrancy-safe file lock**: Replace hand-written `fcntl.flock` in `state_file_lock` with `filelock.FileLock(state_file.with_suffix(".lock"), mode=0o600)`.
- **Uniform child starts and stops**: Migrate `gateway_tune`, `template_sweep`, and `devcontainer` bootstrap onto `run_subprocess` and `spawn_detached(cwd=..., stdout=..., isolate_env=False)`. Keep `spawn_attached` in `service_probe.forward_service` (for caller group and `#8514` SIGTERM cleanup) and replace raw `terminate_process_group` in its `finally` block with `terminate()`, `wait(timeout)`, then `kill()`.
- **Retry policies via tenacity**: Use `tenacity.Retrying` with `clock.sleep` in `core/process.py:_lookup_github_token` and in `ai/gateway_tune.py:_kubectl` with a typed `retry_error_callback`.
- **Static prevention via ast-grep**: Add `process-seam-subprocess` scoped to `src/**` (ignoring `src/devops_cli/core/process.py`) and narrow `process-killpg-guarded` to the surviving helpers.

## Rejected alternatives
- **Unconditional `os.killpg`**: Rejected because signaling the PGID of a non-leader terminates unrelated processes in that group (such as the group leader).
- **psutil `create_time` for process identity**: Rejected because wall-clock steps perturb `create_time`, whereas kernel clock ticks (`start_ticks`) stay constant for the life of the process.
- **Ruff `TID251` ban for `subprocess`**: Rejected because adding a `tests/**` per-file ignore for `TID251` would also suppress existing `time.sleep`, `socket`, and `pydantic_ai` bans in tests.
