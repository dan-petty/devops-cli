# Stop the child tree at a Ctrl+C during the child start

## Why

Closes #8955. `_run_child` starts a child with `subprocess.Popen` and records it before its `try`. Python can raise `KeyboardInterrupt` after any bytecode. One that comes in `Popen.__init__` after the exec loses the `Popen` and its pid, so nothing stops the child. One that comes in `_record_child` goes to `Popen.__exit__`, which waits 0.25 s and does not stop the child. A child that holds the session's token starts in a session of its own, so the terminal sends no Ctrl+C to it, and the child and its descendants run after devops exits. #8401 added `_stop_tree` for the later window only. The test `test_a_ctrl_c_sends_sigint_to_the_group_first_and_then_stops_each_descendant` failed in two CI runs on this gap.

## What Changes

- `_run_child` holds SIGINT while it starts a child: in the main thread it sets a temporary handler that records the signal and raises nothing, and puts the first handler back once the child is recorded, inside the `try`, or when `Popen` raises. A signal that came during the hold is sent again with `signal.raise_signal`, so the first handler acts and `KeyboardInterrupt` comes inside the `try` that calls `_stop_tree(..., interrupted=True)`.
- A worker thread holds nothing (Python runs signal handlers in the main thread only, and `signal.signal` raises `ValueError` elsewhere), and neither does a first handler that `signal.getsignal` gives as None.
- `_record_child` moves into the `try`, and `_forget_child` into its `finally`.
- Tests: a Ctrl+C after a late exec and a Ctrl+C after a late `_record_child` each stop the child and the grandchild with the records `int` then `term`. The first handler is the same object after a run and after a Ctrl+C. A worker thread runs a child with no `ValueError`.
- The requirement "Every child stops with its descendant tree" gets the scenarios.

## Capabilities

- `subprocess-environment`: the stop of the tree holds also for a Ctrl+C during the start.

## Impact

`run_subprocess` in the main thread now sets and restores the SIGINT handler around each child start. A Ctrl+C in the start window reaches the first handler a moment late, after the child exists, and the first handler acts as before.

## Feasibility

On `origin/main` the two new start-window tests fail with `(KeyboardInterrupt, False)` and the records `[]`, as the issue measured, and pass after the change; three repeats of the `ctrl_c` tests pass. `signal.getsignal`, `signal.signal` and `signal.raise_signal` are in the standard library.

## Existing Tool Considered

The Python signal documentation gives this pattern for applications that need high reliability: its own SIGINT handler that raises nothing. CPython `subprocess.run` has the same start window (bpo-25942). psutil walks a known pid, and the lost `Popen` gives none. `signal.pthread_sigmask` was rejected: a child inherits the mask over execve, so git and gh would start with SIGINT blocked. Trio is not a dependency. Cost with the standard library: about 45 lines and 4 tests, 150k tokens and 1 hour.
