# Design

## Decisions

### The child registry has no lock

`_LIVE_CHILDREN`, `_PRIVATE_TMPDIRS` and `_STOPPING` have no lock. Each read of a registry is one `dict.copy()`. Each write is one store, one `pop` or one `clear`:

- `_record_child`: `_LIVE_CHILDREN[child.pid] = child`.
- `_forget_child`: `_LIVE_CHILDREN.pop(pid, None)`.
- `_live_children`: `list(_LIVE_CHILDREN.copy().values())`. The copy comes first, because the thread-safety page of Python 3.15 says that iteration while another thread changes a dict is not safe, and that a copy is.
- `_remove_private_tmpdirs`: `for folder in _PRIVATE_TMPDIRS.copy().values(): folder.cleanup()`.
- `refuse_new_children`: `_STOPPING = True`.
- `reset_child_stop`: `_LIVE_CHILDREN.clear()`, then `_STOPPING = False`.
- `require_child_start_allowed`: `if not _STOPPING: return`.

The lock guarded no compound step. `require_child_start_allowed` released it before `Popen`, so a child could start after a stop began, also with the lock. The known limit of #8514 stays: a child between `Popen` and `_record_child` escapes the stop.

`threading` stays imported for `_PROCESS_RUNNER_LOCK` and `_SigintHold`. `stop_children` already reads the runner without `_PROCESS_RUNNER_LOCK`.

### A private folder is removed before its record goes

`_private_tmpdir` ends with `try: folder.cleanup() finally: _PRIVATE_TMPDIRS.pop(folder.name, None)`. Before, it dropped the record first. A SIGTERM between the two steps then found no record, and the default action ended the process before the removal. Now the stop of a handler finds the folder until it is gone. `TemporaryDirectory.cleanup` ignores a folder that a stop removed first: it runs `_rmtree` only when its finalizer was live or the path exists (Python 3.15.2, `tempfile.py`, `TemporaryDirectory.cleanup`).

### Both handlers are safe

With no lock left, the stop of `SigtermExport` and of `_raise_killed` cannot wait on a lock of the registry. `_raise_killed` keeps its order: `SIG_DFL`, the stop, then `AttemptKilled`.

### The tests race SIGTERM against the end of a call

A test through the public interface cannot make SIGTERM come inside a write of a registry. On the base, the main thread held the lock for a few bytecodes of each write and held the GIL for all of them. So a thread of the same interpreter can send the signal inside a write only when the main thread gives the GIL to it there, and a signal at a random time almost never comes inside a write. On the base, 4 of 4 runs that sent SIGTERM at a random time during a loop of calls with `private_tmpdir` passed.

So a fresh interpreter races SIGTERM against the end of a call with `private_tmpdir` on the main thread. The child of the call moves a tree of 60,000 hard links into its private folder and then writes to a FIFO. A thread of the interpreter reads the FIFO, waits a random time below 0.3 s and sends SIGTERM. The removal of the tree takes longer, so most signals come while the runner removes the folder, and some come while the call ends before the removal. A worker thread runs a child that ignores SIGTERM, so the handler must also stop that child. With the old order of `_private_tmpdir`, the record of the folder was gone during the removal, so the handler did not remove the folder. `TemporaryDirectory.cleanup` detaches its finalizer before it removes the tree, so `sys.exit` does not remove a folder whose removal stopped. The program arms a `faulthandler.dump_traceback_later(exit=True)` watchdog before the race: a hung interpreter ends with exit 1 and the stack of each thread, so the test waits for the exit with no timeout of its own (`docs/TESTING.md`, "Waiting for another thread"). The tests use only the public interface of devops-cli.

With 20 runs at the same time on a 16-CPU host, each case failed in 20 of 20 runs on the base. With `_raise_killed`, the folder of the main call stayed. With `SigtermExport`, the child of the worker thread and both folders stayed. On this change, each case passed in 20 of 20 runs, and each run took at most 16 s.

## Rejected alternatives

- **Replace the `threading.Lock` with a `threading.RLock`.** Rejected: the handler still takes a lock, and it waits when a worker thread holds it. The `signal` documentation says: "Synchronization primitives such as threading.Lock should not be used within signal handlers. Doing so can lead to unexpected deadlocks."
- **Keep the lock for the writers and copy the registry with no lock only in the handler paths, as the refine text of #9818 proposed.** Rejected: the stop path is a writer too. `_live_children` calls `_forget_child` for each ended child (`process.py:1009`), and `_signal_recorded_children` calls it for each stopped child (`process.py:1076`). So the stop still takes the lock that the interrupted thread holds.
- **A handler that only sets a flag, and a later step that stops the children.** Rejected: no loop of devops-cli reads such a flag. The main thread can wait in `child.communicate` for the timeout of the call (`process.py:821`), and a pod gets SIGKILL after 30 s.
