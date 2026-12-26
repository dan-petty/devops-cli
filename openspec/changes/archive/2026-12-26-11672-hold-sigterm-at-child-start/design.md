# Design

## Decisions
- One hold takes both signals. It puts each first handler back before it sends a signal again, because the handler of one signal can raise. One `release` does all of its work, also when a handler raises out of it: a start that fails has only one `release`.
- `restore` puts the last signal back first, so SIGINT goes back after SIGTERM. In the other order, a Ctrl+C can raise before the handler of SIGTERM is back, and a second Ctrl+C can stop the call that goes on. The handler of the hold then stays on SIGTERM, and the process ignores each later SIGTERM.
- `restore` goes on when a handler that is back raises. Without this, a SIGTERM between the two handlers leaves the handler of the hold on SIGINT.
- `restore` changes only a signal that still has the handler of the hold. `_raise_killed` sets the default action, so that a second SIGTERM ends the process, and the hold must not put `_raise_killed` back.
- `spawn_sandbox` and `spawn_attached` hold SIGINT too. A Ctrl+C there had the gap of #8955.
- With both signals, SIGINT goes first and SIGTERM last. So the caller sees the stop of the process and not the Ctrl+C.
- A second SIGTERM during the hold is not sent. The handlers ignore or cannot use it, and the stop runs one time.

## Rejected alternatives
- Two holds, one for each signal. A handler that raises out of the first `release` leaves the second hold in place, and the process then ignores that signal.
- A stop of the unrecorded child in each handler. The handlers have no `Popen` object, and they run in the middle of `Popen.__init__`.
- A test of the parent process id in the child. It needs a change of each program that `devops` starts.
