# Proposal: #11240

## Why
A file or shell tool raises a plain `TimeoutError` when the host does not start its command in 5 s. No layer catches this error. The container then fails, and `publish` does not start.

## What Changes
- A `TimeoutError` of a file or shell tool goes to the model as a failed call, and the run continues.
- A different error of the workspace ends the run with a reason and a failure class. `publish` then records them.

## Capabilities
- `roadmap-tool-errors`: a command that does not start in time is a failed call.
- `roadmap-failure-taxonomy`: an error of the workspace gives the run a class.

## Impact
An implement job, a fix-checks job and a stage job continue after a command that does not start in time. A run that cannot continue writes a result with a failure class. The pull request of this change also delivers #11247, because the two fixes are in the same agents.

The change fits one pull request.

## Feasibility
**The premise holds, but the cause is different.** The issue says that a read took more than 30 s. The error is `local workspace subprocess operation exceeded its grace period`, which `_shielded` of pydantic-ai raises 5 s after the start of a process (`_SPAWN_GRACE`). The log of a fix-checks pod holds this error. A test that sets the grace period to 0 s gives the same error.

## Existing Tool Considered
- pydantic-ai 2.84.0 and pydantic-ai-harness 1.0.0 are the newest releases. A run with these two releases still ended with the same `TimeoutError`, so an update does not fix #11240. The hook `tool_execute_error` and the error `ToolFailed` of pydantic-ai do the work, with about 20 lines of code.
- The change deletes no code.
