# Design

## Decisions
- The signal rule is one function of the runner: refuse a pid below 2, the pid of the caller and the group of the caller, then `killpg` for a leader and `kill` for each other pid. `ProcessFake` applies the same refusals first and then matches only the children that it handed out.
- The start-time check and the signal share one pidfd (`os.pidfd_open`, the check of `process_start_ticks`, then `signal.pidfd_send_signal`). For a leader the call carries `PIDFD_SIGNAL_PROCESS_GROUP` (4, Linux 6.9 and later); EINVAL on an older kernel falls back to `killpg`. Where `os.pidfd_open` does not exist, the runner checks the start time and then signals.
- The records keep `start_ticks` (field 22 of /proc/<pid>/stat). It is stable across clock steps, and a state file cannot hold a pidfd.
- `ProcessFake` gives fake start times to the children that it handed out (`hand_out`) and reads no /proc. `RunningForward` gets its own pid from 2**22, so no real process holds it.
- `spawn_detached` takes `cwd` and `log`; a bootstrap that must read the project config from its working directory passes both.
- `service_probe` already starts its forward in the caller group through `spawn_attached` (#8514), so this change only changes the stop.
- The ast-grep rule covers `src/**` and ignores `core/process.py`. Tests start real children under the hermetic floor, and their move is a separate cost.

## Rejected alternatives
- A Ruff TID251 ban: a `tests/**` ignore also turns off the bans of `time.sleep`, sockets and pydantic_ai.
- psutil `create_time` for identity: it is not stable across clock steps.
- Keep the hand-written flock wrapper: a nested take waits forever.
- Add the start time to `DetachedProcess`: `spawn_detached` returns a raw `Popen`.
