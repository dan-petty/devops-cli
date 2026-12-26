# Proposal: #11672

## Why
A SIGTERM that comes while `devops` starts a child ends `devops` and leaves the child running (#11672). Both handlers of SIGTERM stop only the recorded children: `SigtermExport._stop` and `_raise_killed`. The runner records a child after `subprocess.Popen` returns, so a child between its exec and its record gets no signal. #8955 corrected the same gap for a Ctrl+C only.

## What Changes
- The runner holds SIGTERM together with SIGINT from before `subprocess.Popen` until the record of the child, and then sends it again. `spawn_sandbox` and `spawn_attached` hold both signals in the same way.
- A start that raises sends a held signal again too. Before, the hold dropped it.
- `SigintHold` in `core/sigint_hold.py` is now `SignalHold` in `core/signal_hold.py`, because it holds more than one signal.

The change fits one pull request.

## Capabilities
- `subprocess-environment`: a new requirement for a SIGTERM while a child starts.
- `process-seam` and `roadmap-attempt-evaluation`: the name of the hold.

## Impact
A stopped `devops` leaves no child behind when the signal comes at the start of the child. A SIGTERM that comes during a start takes effect when the start ends, which is some milliseconds later. A worker thread still holds nothing: Python runs handlers in the main thread only.

## Feasibility
In a fresh interpreter with a real child, a SIGTERM after the exec left the child and its grandchild running with both handlers. With the hold, both end.

## Existing Tool Considered
The standard library covers the need: `signal.signal`, `signal.getsignal` and `signal.raise_signal`. `signal.pthread_sigmask` is no option, because a child inherits the mask of its parent across the exec and would then ignore the stop. The alternatives check of the issue found no maintained library for this gap. The change adds about 40 lines and no dependency.
