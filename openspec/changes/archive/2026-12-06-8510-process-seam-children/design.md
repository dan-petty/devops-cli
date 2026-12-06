# Design

## Decisions
- The signal rule is one method of the runner. It refuses a pid below 2, the pid of the caller and the group of the caller. Then it calls `killpg` for a leader and `kill` for each other pid. `ProcessFake` applies the same refusals first. Then it matches only the children that it handed out.
- The start-time check and the signal share one pidfd. The runner opens it with `os.pidfd_open`, reads `process_start_ticks`, and sends the signal with `signal.pidfd_send_signal`. For a leader the call carries the group flag `PIDFD_SIGNAL_PROCESS_GROUP` (4, Linux 6.9 and later).
- On EINVAL for the flag, the runner reads the start time again and then calls `killpg`. A changed time sends nothing, because `killpg` has no pidfd.
- Where `os.pidfd_open` does not exist, or fails with an error other than a missing process, the runner checks the start time and then signals. A refused pidfd must not drop the stop of a live forward.
- The records keep `start_ticks`, field 22 of /proc/<pid>/stat. The seam reads it. `ProcessFake` gives fake start times to the children that it handed out, and it reads no /proc.
- `RunningForward` gets its own pid from 2**22. No real process holds such a pid.
- `spawn_detached` takes `cwd` and `log`. A bootstrap that must read the project config from its working directory passes both.
- `service_probe` already starts its forward in the caller group through `spawn_attached` (#8514). So this change only changes the stop.
- The ast-grep rule covers `src/**` and ignores `core/process.py`. Tests start real children under the hermetic floor, and their move is a separate cost.

## Rejected alternatives
- A Ruff TID251 ban of the subprocess names. The ban list at `pyproject.toml:377-386` also holds `time.sleep`, the `socket` functions, `psutil` and the pydantic_ai names. A grep of `subprocess.run(` and its four peers finds 190 calls in 71 test files, so a ban would need a test ignore. A test ignore of TID251 turns off every ban for the tests, not only the subprocess names.
- psutil `create_time` for the identity of a process. The records already hold field 22 of /proc/<pid>/stat, a value in clock ticks after boot. The seam reads it with one file read and no library.
- Keep the hand-written flock wrapper. `tests/k8s/test_k8s_port_forward_daemon.py::test_a_nested_take_of_the_state_lock_in_one_thread_fails_at_once` hung for the full 30 s bound on the wrapper. With `FileLock` the second take raises `RuntimeError` at once.
- Add the start time to the `DetachedProcess` protocol. `DefaultProcessRunner.spawn_detached` returns a raw `subprocess.Popen` (`core/process.py:1145`), and a `Popen` has no start time. The runner methods read it by pid.
- A pidfd as the only way to signal. ADR 0051 (line 27) rejects it as the main tool. A state file cannot hold a pidfd, and the group flag needs Linux 6.9. So the pidfd serves only the start-time check, and the two-step path stays as the fallback.
