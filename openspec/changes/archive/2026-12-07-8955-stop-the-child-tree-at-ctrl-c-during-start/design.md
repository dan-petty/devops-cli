# Design

## Decisions

### A temporary handler, not a signal mask

A blocked signal stays blocked in the child (the mask survives execve), so git and gh would start with SIGINT blocked. A handler that Python runs in the main thread holds the signal only in devops.

### Release inside the try

The first handler goes back in the `try`, after the child is recorded, so the re-sent signal raises `KeyboardInterrupt` where `_stop_tree` runs. A raise at any later point is inside the same `try`.

### Held class with start, release and restore

`_SigintHold.start()` decides whether a hold is possible, `release()` puts the handler back and re-sends a held signal, and `restore()` puts it back with no signal. The outer `finally` calls `restore()`, so the handler comes back also when `Popen` raises.

### A worker thread and a foreign handler

Neither holds anything: the call to `signal.signal` raises `ValueError` outside the main thread, and a handler that Python did not install gives None from `signal.getsignal` and cannot be set again.

## Rejected alternatives

- Make the test wait until the child is recorded before the Ctrl+C. Rejected: the test then passes, and a real Ctrl+C still hits the gap.
- Block SIGINT with `signal.pthread_sigmask`. Rejected: a child inherits the mask.
- Walk all children of devops after a Ctrl+C. Rejected: other threads can have children too.
