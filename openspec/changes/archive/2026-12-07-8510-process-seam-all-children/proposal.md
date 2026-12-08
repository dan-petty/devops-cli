# Proposal: #8510

## Why
Three modules (`ai/gateway_tune.py`, `ai/review/template_sweep.py`, and `commands/devcontainer.py`) start child processes outside `devops_cli.core.process`, and no static rule blocks a new bypass. Additionally, `_terminate_process_group_os` signals the whole group of a non-leader PID, `/proc/<pid>/stat` liveness and start-time checks run outside the `ProcessRunner` seam with a separate signal call after the check, `state_file_lock` wraps `fcntl.flock` directly and hangs on a nested lock in one thread, `k8s/service_probe.py` stops its forward with SIGTERM only and no wait, and `_lookup_github_token` hand-writes a retry loop.

## What Changes
- Move `_terminate_process_group_os` into `DefaultProcessRunner.terminate_process_group`, refusing `pid <= 1`, self PID, and caller PGID, calling `os.killpg` only when `os.getpgid(pid) == pid` and `os.kill` otherwise.
- Add `start_ticks` race closing via `os.pidfd_open` and `signal.pidfd_send_signal(..., _PIDFD_SIGNAL_PROCESS_GROUP)` (falling back to `getpgid`/`killpg` on `EINVAL`).
- Add `process_start_ticks` and `process_is_running` to `ProcessRunner`, `DefaultProcessRunner`, module wrappers in `core/process.py`, and `ProcessFake`; remove `/proc` reads and `isolate_proc_root` from tests outside `tests/core/test_process_contract.py`.
- Replace `state_file_lock` with `filelock.FileLock(..., mode=0o600)` and add `filelock` to `[project].dependencies` if missing.
- Route `ai/gateway_tune.py`, `ai/review/template_sweep.py`, and `commands/devcontainer.py` through `run_subprocess` and `spawn_detached` (adding `cwd`, `stdout`, and `new_session` options), convert kubectl and gh token retries to `tenacity`, and use `clock.monotonic` in `gateway_tune._wait_for_running`.
- Update `k8s/service_probe.py` forward teardown to `terminate()`, `wait(timeout)`, then `kill()`.
- Add ast-grep rule `process-seam-subprocess`, update `process-killpg-guarded`, update `ARCHITECTURE.md` and `docs/TESTING.md`, and move affected test suites to `process_fake`.

## Capabilities

### New Capabilities
- `process-seam`: Unified process seam contracts for child creation, start-time identity, race-free process-group signaling, state file locking, and ast-grep bypass prevention.

### Modified Capabilities
- None.

## Impact
- **Core process seam**: `src/devops_cli/core/process.py`, `tests/support/fakes/process.py`, `tests/support/kubectl_calls.py`, `tests/support/git_recording.py`
- **Callers**: `src/devops_cli/k8s/port_forward_daemon.py`, `src/devops_cli/k8s/tunnel.py`, `src/devops_cli/commands/k8s/networking.py`, `src/devops_cli/k8s/service_probe.py`, `src/devops_cli/ai/gateway_tune.py`, `src/devops_cli/ai/review/template_sweep.py`, `src/devops_cli/commands/devcontainer.py`
- **Static checks & Docs**: `.ast-grep/rules/process-seam-subprocess.yml`, `.ast-grep/rule-tests/process-seam-subprocess-test.yml`, `.ast-grep/rules/process-killpg-guarded.yml`, `.ast-grep/rule-tests/process-killpg-guarded-test.yml`, `pyproject.toml`, `ARCHITECTURE.md`, `docs/TESTING.md`
- **Tests**: `tests/core/test_process_contract.py`, `tests/core/test_process.py`, `tests/k8s/test_k8s_port_forward_daemon.py`, `tests/k8s/test_k8s_tunnel.py`, `tests/ai/test_ai_gateway_tune.py`, `tests/ai/review/test_review_template_sweep.py`, `tests/commands/test_devcontainer.py`, `tests/commands/k8s/test_k8s_searxng_check.py`, `tests/conftest.py`, `tests/invariants/test_hermetic_floor.py`

## Feasibility
Verified directly in `src/devops_cli/core/process.py`, `src/devops_cli/k8s/port_forward_daemon.py`, `src/devops_cli/k8s/tunnel.py`, `src/devops_cli/commands/k8s/networking.py`, `src/devops_cli/k8s/service_probe.py`, `src/devops_cli/ai/gateway_tune.py`, `src/devops_cli/ai/review/template_sweep.py`, `src/devops_cli/commands/devcontainer.py`, `filelock==4.3.3` in the environment, and `os.pidfd_open`/`signal.pidfd_send_signal` behavior on the Linux kernel.

## Existing Tool Considered
Uses stdlib `os.pidfd_open`, `signal.pidfd_send_signal`, `os.killpg`, `os.getpgid`, `os.kill`, pinned `filelock==4.3.3` (`uv.lock`), pinned `tenacity==9.1.4`, pinned `ast-grep-cli==0.51.3`, and the existing `ProcessRunner` seam.
