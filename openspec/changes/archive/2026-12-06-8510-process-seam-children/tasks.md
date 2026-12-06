# Tasks

## 1. The signal rules and the start-time methods of the seam

Kind: behavior.

- [x] 1.1 Write the contract cases of `tests/core/test_process_contract.py`. They cover the group signal of a leader and the signal to a non-leader in a foreign group and in the group of the caller. They cover the refusals, an ended child, and a start time that does not agree. They cover `process_start_ticks` and `process_is_running` on both runners, and the signal-0 fallback with no /proc. They cover a refused `os.pidfd_open`, a missing `os.pidfd_open`, EINVAL for the group flag, and a non-leader with a start time. Add `RunningChild` and the start-time and liveness answers to `ProcessFake`.
  - Verification: `$ uv run --no-sync pytest -n 4 tests/core/test_process_contract.py`
- [x] 1.2 Move the body of `_terminate_process_group_os` into `DefaultProcessRunner.terminate_process_group` with the leader rule and the pidfd check. Add `process_start_ticks` and `process_is_running` to the runner, the protocol and the module, and delete `os_module`. Add `cwd` and `log` to `spawn_detached`. Add `wait`, `terminate` and `kill` to `DetachedProcess`. Delete the tests of the old function that mock `os`.
  - Verification: `$ uv run --no-sync pytest -n 4 tests/core`

## 2. The state lock and the records

Kind: behavior.

- [x] 2.1 Write the failing test of a nested take of the state lock in `tests/k8s/test_k8s_port_forward_daemon.py`.
  - Verification: `$ uv run --no-sync pytest -n 4 tests/k8s/test_k8s_port_forward_daemon.py`
- [x] 2.2 Use `filelock.FileLock` in `state_file_lock` and add `filelock` to `[project].dependencies`. Make the records, the stops, and the spawn of the forwards and the tunnel use the seam. Move the tests of the daemon and the tunnel to `process_fake`. Delete `isolate_proc_root` and the real stand-in child.
  - Verification: `$ uv run --no-sync pytest -n 4 tests/k8s tests/invariants/test_hermetic_floor.py`

## 3. The bypasses

Kind: behavior.

- [x] 3.1 Move the tests of `gateway_tune`, `template_sweep`, the devcontainer bootstrap and the forward of the probe to `process_fake` and the clock fixture. Add the cases for a missing kubectl and for a forward that ignores SIGTERM. See them fail.
  - Verification: `$ uv run --no-sync pytest -n 4 tests/ai/test_ai_gateway_tune.py tests/ai/review/test_review_template_sweep.py tests/commands/test_devcontainer.py tests/commands/k8s/test_k8s_searxng_check.py`
- [x] 3.2 Start the children of the three sites through the seam. Use tenacity for the kubectl retry and the gh token lookup. Read the deadline of `_wait_for_running` from `clock.monotonic`. End the forward of the probe with `terminate`, `wait` and `kill`.
  - Verification: `$ uv run --no-sync pytest -n 4 tests/ai tests/commands/test_devcontainer.py tests/commands/k8s tests/k8s tests/core`

## 4. The rule and the documents

Kind: documentation.

- [x] 4.1 Add the ast-grep rule `process-seam-subprocess` with its rule test. Update the rule `process-killpg-guarded`.
  - Verification: `$ uv run --no-sync ast-grep test --skip-snapshot-tests`
  - Verification: `$ uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all`
- [x] 4.2 Update ARCHITECTURE.md, docs/TESTING.md and the `process_table` marker text.
  - Verification: `$ uv run --no-sync devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
