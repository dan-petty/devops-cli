# Design

## Decisions

### The handler runs the stop itself

In the stop branch (the previous handler is `SIG_DFL` or None), `SigtermExport.__call__` does these steps:

1. It keeps the deferral of #9487 first: while `main.py` counts the exit, the handler waits for both points.
2. When `_STOP_RUNNING` is set, it returns. A second SIGTERM during the stop starts no second stop.
3. It sets `_STOP_RUNNING` and reads `start = time.monotonic()`.
4. It refuses new children (one store, #9818) and takes the command in flight.
5. It starts the export on the daemon thread `devops-otel-sigterm`.
6. It runs `_stop_seam_children(signum)` on its own thread: the walk, SIGTERM, the grace from after the walk, SIGKILL to each survivor, and the removal of the folders. A fault goes to `sys.excepthook` and is raised again.
7. In a `finally` block, it joins the export for `max(0, start + _EXPORT_SECONDS - time.monotonic())`, sets `SIG_DFL`, and sends SIGTERM again. It clears `_STOP_RUNNING` only when that send returns, which happens for PID 1 and for the recorder of a test.

The steps run in sequence on one thread, so the SIGKILL and the removal always come before the second send of SIGTERM. No outer timer can fire before the inner one. The branch for a previous handler that is `SIG_IGN` or a callable does not change: the export thread, a join of `_EXPORT_SECONDS`, then the previous handler.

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
- The interpreter sets `DEFAULT_CHILD_STOP_GRACE_SECONDS` of `devops_cli.config.defaults` to 2.0 s before it imports the process seam and the handler, so both copies of the grace are short. The probe in the proposal shows that the base still fails for the same reason with that grace.
- Each interpreter arms `faulthandler.dump_traceback_later(exit=True)` after its imports, so a hang ends with exit 1 and a stack. The test waits for the exit with no timeout of its own (`docs/TESTING.md`, "Waiting for another thread").
- An in-process test replaces `signal.signal` and `signal.raise_signal` with one recorder, and records the thread of each `stop_children` call of the fake runner. The handler must stop the children on the main thread, before `SIG_DFL` and the second send.

## Rejected alternatives

- **A stop thread that the handler joins with no deadline after the export join, as the refine text of #9816 proposed.** Rejected: `Thread._bootstrap_inner` (Python 3.15.2) sets `_started` before it takes `_active_limbo_lock`. When the interrupted main thread holds that lock, the stop thread never runs its target, and a join with no deadline waits until SIGKILL. The prototype in the proposal ran the stop inline while the main thread held the lock: exit `-15` after 6,063 ms, the child ended and the folder was gone.
- **The grace plus a fixed margin on the join.** Rejected: the same lock window stops the thread before its target, so the margin runs out and the process ends with no SIGKILL. The removal of a folder also has no bound: a large git clone takes longer than a fixed margin.
- **One absolute deadline from the start of the handler, passed to `stop_children`.** Rejected: the walk then shortens the grace of each child. The keyword would also change the `ProcessRunner` protocol and the five other `stop_children` methods (`process.py:1249`, `process.py:1372`, `tests/support/fakes/process.py:427`, `tests/support/git_recording.py:136`, `tests/core/test_process.py:226`). The inline stop does not need it, because its steps run in sequence.
- **Set `SIG_DFL` first, so a second SIGTERM ends the process at once.** Rejected: in the prototype, a second SIGTERM 1 s after the first ended the process after 1,033 ms, and the child and the folder stayed. In an Argo pod, a nested devops gets the SIGTERM of the pod and then the SIGTERM of the stop of its parent devops, so a second SIGTERM is a real case.
