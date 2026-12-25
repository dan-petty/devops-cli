# Proposal: #11456

## Why

A sweep can swallow the SIGTERM that stops it (#11456). The handler of `sigterm_raises` in `src/devops_cli/roadmap/attempt_kill.py` raises `AttemptKilled` one time and sets the default action back. When SIGTERM comes while pydantic-core runs a serializer, pydantic-core changes `AttemptKilled` into `PydanticSerializationError`, which is an `Exception`. The row runner counts a failed row, the next row starts, and nothing remembers the stop. SIGKILL then ends the pod after the grace period, and the sweep lock stays for up to 300 seconds.

## What Changes

- The handler also keeps that SIGTERM came. The block of `sigterm_raises` always ends with `AttemptKilled` after SIGTERM, also when its code changed that exception or caught it.
- `raise_if_killed` raises `AttemptKilled` when SIGTERM came in the block that runs. `keep_going` calls it at the end of each part of a sweep, and `run_due_jobs` calls it at the end of each row. So no later row and no later repository starts, and the stopped row has no result: no success, no failure, no due mark and no entry in the failure ledger.
- The agent phase of the stage Job gives the class of the kill outside the block, so a changed stop has its class too.

## Capabilities

- `roadmap-attempt-evaluation`: a new requirement for the end of a `sigterm_raises` block.
- `roadmap-sweep`: the requirement for the status of a stopped sweep.

## Impact

The steps review, cleanup and fix-checks and the phases of the stage Job use the same block, so a swallowed stop ends each of them as a kill too. A row that catches the stop and works on still runs to its end before the sweep ends. The change fits one pull request.

## Feasibility

- A test sends a real SIGTERM in a pydantic serializer of a row of `devops roadmap sweep`. On the base the log holds `The row retitle of example/repository failed, and the run goes on`, with `Error calling function ... AttemptKilled: SIGTERM`, the row `repair` starts, and the command ends with status 1. This is the log of #11456.
- With a row that catches the stop, the command on the base ends with status 0.

## Existing Tool Considered

No tool applies: the change keeps one fact that the signal handler of the project knows. The change is about 20 lines of code. The cost is about 100k tokens and 1 hour with the checks.
