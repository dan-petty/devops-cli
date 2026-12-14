# Proposal: #9818

## Why

A SIGTERM handler of devops-cli can wait forever on `_CHILD_STOP_LOCK`, the lock of the recorded children (#9818). The lock is a `threading.Lock` (`src/devops_cli/core/process.py:75`), which is not reentrant. The thread that starts a child holds it in `_record_child`, `_forget_child` and `_private_tmpdir`. Two handlers take the same lock on the main thread. `SigtermExport.__call__` takes it through `refuse_new_children()`. `attempt_kill._raise_killed` takes it through `stop_children()`, in `_live_children` and `_remove_private_tmpdirs`.

CPython runs a Python signal handler on the main thread at the next bytecode, also inside a `with` block that holds the lock. Then the handler waits for a lock that only its own thread can release. The process does not stop its children, does not export its telemetry, and runs until a SIGKILL.

The lock guards no compound step. Each statement under it is one dict operation or one store of a global. `require_child_start_allowed` releases the lock before `Popen`, so the lock never made the check and the start one atomic step.

## What Changes

- Delete `_CHILD_STOP_LOCK` and each of its nine `with` blocks in `src/devops_cli/core/process.py`. Each read of a registry becomes one `dict.copy()`. Each write becomes one store, one `pop` or one `clear`. `refuse_new_children()` and `reset_child_stop()` set `_STOPPING` with one store. `require_child_start_allowed()` reads it with no lock.
- `_private_tmpdir` removes its folder first and drops the record of the folder after. So a SIGTERM during the removal still finds the folder in the registry.
- The comment on `_LIVE_CHILDREN`, the docstrings of the registry functions and the docstring of `roadmap/attempt_kill.py` say that no step of the stop takes a lock.
- `ARCHITECTURE.md` says that the SIGTERM stop takes no lock.
- The change alters what a SIGTERM handler does when it interrupts a write to a registry. So it carries a spec delta for `subprocess-environment`.

## Criteria

These are the acceptance criteria of #9818. The tasks and the tests below map each one.

- A test: a SIGTERM handler that runs on a thread that holds the lock of the recorded children returns, and the stop of the children still runs.

## Capabilities

- `subprocess-environment`: ADDED requirement "No SIGTERM handler waits on a lock of the child registry". MODIFIED requirement "A child start after the stop begins is refused": the stopping flag is one store with no lock.

## Impact

- Code: `src/devops_cli/core/process.py`, the docstring of `src/devops_cli/roadmap/attempt_kill.py`.
- Tests: `tests/roadmap/test_attempt_kill.py`, and the new support module `tests/support/sigterm_children.py`. The `SigtermExport` scenario of the new requirement has its test in `tests/telemetry/test_sigterm_export.py`. That test also needs the inline stop of #9816, so the tasks of change `9816-sigterm-child-stop` add it.
- Documents: `ARCHITECTURE.md`, section 3, "Process groups".
- The `ProcessRunner` protocol and `DefaultProcessRunner.stop_children` do not change.
- The change fits one pull request. That pull request also holds #9816, because both issues change the same files, and the fix of #9816 is safe only after this fix.

## Feasibility

- A probe on the base (CPython 3.15.2, GIL build) put the main thread in `with process._CHILD_STOP_LOCK:` and called `signal.raise_signal(signal.SIGTERM)` with `install_sigterm_export()` and a `faulthandler` watchdog of 3 s. The probe exited 1. The watchdog stack was `process.py:1093 refuse_new_children` <- `sigterm_export.py:186 _refuse_new_children` <- `sigterm_export.py:245 __call__`.
- The Python `signal` documentation says: "Python signal handlers are always executed in the main Python thread of the main interpreter, even if the signal was received in another thread." It also says: "Synchronization primitives such as threading.Lock should not be used within signal handlers. Doing so can lead to unexpected deadlocks."
- The "Thread Safety Guarantees" page of Python 3.15 lists `d[key] = value`, `del d[key]` and `d.pop(key)` as single-item writes that are "safe to call from multiple threads and will not corrupt the dictionary". It lists `d.copy()` and `clear()` as operations that hold the per-object lock for their duration. The Python FAQ, "What kinds of global value mutation are thread-safe?", lists `D[x] = y` and `x = y` as atomic under the GIL.
- `_live_children` and `_signal_recorded_children` call `_forget_child`, a writer, on the stop path (`process.py:1009`, `process.py:1076`). So a lock kept for the writers alone still blocks the stop.

## Existing Tool Considered

- The alternatives check of #9818 found no library ("none"). Its known fixes are in the standard library: a reentrant lock, or a handler that only sets a flag. The design records why each is rejected.
- This change uses the atomic operations of the built-in `dict` and of a global store. It adds no library and no new code. It deletes `_CHILD_STOP_LOCK` and its nine `with` blocks.
- Cost to build: about 30 minutes and 10,000 tokens with the tests. Nothing stays to keep.
