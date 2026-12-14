# Design

## Decisions

### The handler runs the stop itself

In the stop branch (the previous handler is `SIG_DFL` or None), `SigtermExport.__call__` does these steps:

1. It keeps the deferral of #9487 first: while `main.py` counts the exit, the handler waits for both points.
2. When `_STOP_RUNNING` is set, it returns. A second SIGTERM during the stop starts no second stop.
3. It sets `_STOP_RUNNING` and reads `start = time.monotonic()`.
4. In a `try` block, it refuses new children (one store, #9818) and takes the command in flight.
5. It starts the export on the daemon thread `devops-otel-sigterm`.
6. In the `finally` block of that start, it runs `_stop_seam_children(signum)` on the thread of the handler, which is the main thread. The stop is the walk, SIGTERM, the grace from after the walk, SIGKILL to each survivor, and the removal of the folders. So the stop runs also when the export thread does not start, for example in a pod at its limit of pids.
7. A fault of steps 4 to 6 goes to `sys.excepthook` and the handler raises it again.
8. In the `finally` block of the `try`, it joins the export for `max(0, start + _EXPORT_SECONDS - time.monotonic())`, sets `SIG_DFL`, and sends SIGTERM again. It clears `_STOP_RUNNING` only when that send returns, which happens for PID 1 and for the recorder of a test. So a fault never leaves `_STOP_RUNNING` set.

The steps run in sequence on one thread, so the SIGKILL and the removal always come before the second send of SIGTERM. No outer timer can fire before the inner one. The branch for a previous handler that is `SIG_IGN` or a callable keeps its steps. It starts the export thread, joins it until `_EXPORT_SECONDS` after its start, and calls the previous handler.

### The flush ends before the wait of the handler

The export thread counts the command and ends its span before it flushes. So a flush with the same bound as the join starts later and ends after the join. The join then cuts off a flush that keeps to its own bound. Each branch gives the export thread a deadline: the flush gets the time that is left until `_EXPORT_MARGIN_SECONDS` (1 s) before the end of the join. The join stays at 5 s, so a nested devops still exports inside the 6 s stop grace of its parent.

`_raise_killed` keeps `SIG_DFL` first (the requirement "The attempt handler stops the children that worker threads started"). So the two handlers act differently on a second SIGTERM. The attempt handler raises `AttemptKilled`, and its caller writes a result in the grace of the pod.

### The grace stays after the walk

`_signal_recorded_children` keeps its grace deadline after the walk and the SIGTERM sends, so each child gets the full `DEFAULT_CHILD_STOP_GRACE_SECONDS`. The grace stays above the 5 s that a nested devops child takes to export (`src/devops_cli/config/defaults.py:1391-1395`). The `ProcessRunner` protocol does not change.

### Timing

t0 is the start of the handler. One child ignores SIGTERM.

- t0 + 2 to 10 ms: the copy of the registry, the psutil walk and the SIGTERM sends.
- t_walk + 6.0 s: SIGKILL to each survivor and each walked descendant.
- Then the removal of the folders: milliseconds for a small folder.
- Then the join of the export until t0 + 5.0 s at most, and the second send of SIGTERM.

The handler ends after max(walk + 6.0 s + SIGKILL + removal, 5.0 s): about 6.05 s for a small folder. A child that obeys SIGTERM ends the stop at the next poll of 0.05 s. The MCP server sum (`tests/ai/mcp/test_mcp_http.py`, `test_the_stop_grace_outlasts_each_tool_of_a_role_endpoint`) uses constants that do not change.

### The tests

- A fresh interpreter with `install_sigterm_export()` runs a `sh` child with `private_tmpdir=True`. The child ignores SIGTERM and records each SIGTERM in a file. Its grandchild is in another session and ignores SIGTERM. The test sends one SIGTERM, and in a second case a second SIGTERM once the file holds the first. The interpreter must end with `-SIGTERM`, with the child and grandchild ended, one recorded SIGTERM, and no folder.
- The child reads one line of standard input before it writes its pid and `$TMPDIR`, and the interpreter sends that line. `_run_child` sends the input only after `_record_child`, so the SIGTERM of the test always comes after the record. The test `test_sigterm_of_a_devops_process_removes_the_private_tmpdir_of_its_child` of `tests/core/test_process_contract.py` gets the same handshake.
- Each interpreter keeps the real grace of 6 s. No program changes a name of devops-cli for the grace. The fresh-interpreter tests sit in the contract suite of the process runner, `tests/core/test_process_contract.py` (`docs/TESTING.md`, "Doubles").
- In the case with a second SIGTERM, the test checks that the child still runs after the second send. The stop sends SIGKILL only at its end, so the check shows that the second SIGTERM came during the stop.
- Each interpreter arms `faulthandler.dump_traceback_later(exit=True)` after its imports, so a hang ends with exit 1 and a stack. The test waits for the exit with no timeout of its own (`docs/TESTING.md`, "Waiting for another thread").
- An in-process test replaces `signal.signal` and `signal.raise_signal` with one recorder, and records the thread of each `stop_children` call of the fake runner. The handler must stop the children on the main thread, before `SIG_DFL` and the second send.
- An in-process test makes the start of the export thread fail, and in a second case the stop. The fault must reach `sys.excepthook` and leave the handler. The handler must still send `SIG_DFL` and SIGTERM again, and a second call must run the stop again.
- An in-process test holds each metrics export of the OTLP fake, and another flush holds the tracer for 0.5 s. The export thread must end before the handler returns, for `SIG_DFL` and for `SIG_IGN`.

## Rejected alternatives

- **A stop thread that the handler joins with no deadline after the export join, as the refine text of #9816 proposed.** Rejected: `Thread._bootstrap_inner` (Python 3.15.2) sets `_started` before it takes `_active_limbo_lock`. When the interrupted main thread holds that lock, the stop thread never runs its target, and a join with no deadline waits until SIGKILL. The prototype in the proposal ran the stop inline while the main thread held the lock: exit `-15` after 6,063 ms, the child ended and the folder was gone.
- **The grace plus a fixed margin on the join.** Rejected: the same lock window stops the thread before its target, so the margin runs out and the process ends with no SIGKILL. The removal of a folder also has no bound: a large git clone takes longer than a fixed margin.
- **One absolute deadline from the start of the handler, passed to `stop_children`.** Rejected: the walk then shortens the grace of each child. The keyword would also change the `ProcessRunner` protocol and the five other `stop_children` methods (`process.py:1249`, `process.py:1372`, `tests/support/fakes/process.py:427`, `tests/support/git_recording.py:136`, `tests/core/test_process.py:226`). The inline stop does not need it, because its steps run in sequence.
- **Set `SIG_DFL` first, so a second SIGTERM ends the process at once.** Rejected: in the prototype, a second SIGTERM 1 s after the first ended the process after 1,033 ms, and the child and the folder stayed. In an Argo pod, a nested devops gets the SIGTERM of the pod and then the SIGTERM of the stop of its parent devops, so a second SIGTERM is a real case.
