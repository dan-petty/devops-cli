# Proposal: #9816

## Why

A SIGTERM of devops-cli can end the process before the stop of the recorded children ends (#9816). Then a child that outlives SIGTERM keeps running, and its private `TMPDIR` folder (#9775) stays.

`SigtermExport.__call__` (`src/devops_cli/telemetry/sigterm_export.py:254-270`) starts the stop on the thread `devops-child-stop` and joins it with a deadline of `DEFAULT_CHILD_STOP_GRACE_SECONDS` from the start of the handler. The stop (`_signal_recorded_children` in `src/devops_cli/core/process.py`) first walks the children and their descendants and sends SIGTERM. Only then does it start its own grace of the same length. So the join always returns first when a child outlives SIGTERM. The handler sets `SIG_DFL` and sends SIGTERM again, and the process ends. The daemon stop thread never sends SIGKILL and never removes the folders.

## What Changes

- `SigtermExport` runs the stop itself, on the main thread, inside the handler, as `attempt_kill._raise_killed` already does. It sends SIGTERM again only after the stop returns: the walk, SIGTERM, the full grace from after the walk, SIGKILL, and then the removal of the folders. The thread `devops-child-stop` goes.
- The export still starts first, on its own daemon thread. The handler waits for it until `_EXPORT_SECONDS` after the start of the handler. So a stalled export never delays the stop, and a stalled stop never cuts the export short. The flush of the export ends `_EXPORT_MARGIN_SECONDS` before that wait, in each branch of the handler.
- A second SIGTERM during the stop returns at once (`_STOP_RUNNING`). The first stop still sends SIGKILL and removes the folders.
- A fault of the export start or of the stop goes to `sys.excepthook`. The stop still runs when the export thread does not start. The handler then still waits for the export and sends SIGTERM again.
- The docstring of `CONST_CHILD_TMPDIR_PREFIX` and the bullet "Private TMPDIR" of `ARCHITECTURE.md` no longer name a SIGTERM that `SigtermExport` handles as a cause of a folder that stays. A second SIGTERM during the stop of an attempt still leaves the folder.
- The change alters when a SIGTERM ends devops-cli and what it leaves. So it carries a spec delta for `subprocess-environment`.

## Criteria

These are the acceptance criteria of #9816. The tasks and the tests below map each one.

- A test: a fresh interpreter with `install_sigterm_export()` runs a child that ignores SIGTERM, gets SIGTERM, and ends; the child does not run after the interpreter ended.
- A test: in the same run, the private `TMPDIR` folder of the child does not exist after the interpreter ended.

## Capabilities

- `subprocess-environment`: MODIFIED requirements "SIGTERM stops the children that the seam started" and "The stop of the recorded children removes the open private folders". ADDED requirement "A fault or a second SIGTERM in the stop of SigtermExport still ends the process". ADDED requirement "The flush of the SIGTERM export ends before the handler stops waiting for it".

## Impact

- Code: `src/devops_cli/telemetry/sigterm_export.py`, the docstring of `CONST_CHILD_TMPDIR_PREFIX` in `src/devops_cli/config/constants.py`.
- Tests: `tests/core/test_process_contract.py`, `tests/telemetry/test_sigterm_export.py` and `tests/support/sigterm_children.py`.
- Documents: `ARCHITECTURE.md`, section 3, bullets "Process groups" and "Private TMPDIR".
- A handler with a child that ignores SIGTERM takes the walk, the 6 s grace, the SIGKILL and the removal of the folders: about 6.05 s for a small folder. It takes at least the 5 s of the export when a child obeys SIGTERM and the export stalls. Each pod grace (15 s in the Service exit slot, 30 s for a Job, 120 s for a stage pod) keeps 7 s or more spare.
- Only SIGKILL ends a `SigtermExport` stop early. `_raise_killed` keeps `SIG_DFL` first, so a second SIGTERM still ends an attempt at once.
- The change depends on #9818 in the same pull request: a stop on the main thread is safe only when no step of it takes a lock that the interrupted thread can hold.
- The change fits one pull request, together with #9818.

## Feasibility

- A probe on the base (CPython 3.15.2) ran the reproduction of #9816 with a fresh interpreter. The child ignored SIGTERM and read one line of standard input before it wrote its pid and `$TMPDIR`. With the grace at 6.0 s, the interpreter exited `-15` after 6,029 ms, the child still ran, and the folder still existed. With `DEFAULT_CHILD_STOP_GRACE_SECONDS` set to 2.0 s in `devops_cli.config.defaults` before the other imports, it exited `-15` after 2,017 ms and 2,030 ms, with the same result.
- `threading.Thread._bootstrap_inner` (Python 3.15.2) calls `self._started.set()` before `with _active_limbo_lock:`, and `_active_limbo_lock` is a `_thread.RLock`. So when the main thread holds that lock, `Thread.start()` returns, but the new thread never runs its target.
- A prototype replaced `_CHILD_STOP_LOCK` with `contextlib.nullcontext()` and ran the stop inline in a handler, while the main thread held `threading._active_limbo_lock`. One SIGTERM: exit `-15` after 6,063 ms, the child ended, the folder was gone, and the export thread was still blocked. A second SIGTERM 1 s later, absorbed by a guard: exit `-15` after 6,035 ms, the child ended and the folder was gone. With `SIG_DFL` set first, the second SIGTERM ended the process after 1,033 ms, and the child and the folder stayed.

## Existing Tool Considered

- psutil (BSD-3-Clause, already a dependency, verdict `in-use` in #9816) keeps the walk (`children(recursive=True)`), the signals (`send_signal`) and the grace wait (`wait_procs`) in `_signal_recorded_children`. It cannot keep the process alive until the stop ends, and it does not remove the private folders.
- The shape follows `Arbiter.stop` of gunicorn: limit, signal, reap and SIGKILL on one thread. mirakuru stops a process tree but is LGPL-3.0-or-later. trio needs an async runtime that devops-cli does not run.
- The change deletes the thread `devops-child-stop`, the shared join deadline and the import of `DEFAULT_CHILD_STOP_GRACE_SECONDS` in `sigterm_export.py`. It adds about 15 lines.
- Cost to build: about 2 hours and 40,000 tokens with the tests, the spec deltas and the documents. The code to keep is the order of steps in one handler.
