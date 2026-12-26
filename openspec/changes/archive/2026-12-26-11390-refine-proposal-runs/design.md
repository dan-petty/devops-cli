# Design

## Context
A unit of refine runs `prepare`, `agent`, `read`, `judge` and `publish` in one pod, one after the other. Only `agent` and `judge` hold the model key, and only the other three hold the App key (ADR 0061).

## Decisions

### D1: The proposal runs are threads of the container `agent`
Two proposal pods would each need the clone, the read of the issue and a phase with the App key after it, so more pods would hold a key and more requests would go to GitHub. The runs of one container share the clone, which they mount read only, and the one read of the issue. The time of a run is the time of model calls, so threads are enough.

A run has its own copy of the context variables (`bind_context`), its own tally, event loop and model client. So the request labels, the trace and the spend of a run stay its own.

### D2: Code checks before the comparison
`read` decides on each draft as it does on one draft, with one read of the roadmap for all, and it checks the item out once. Only a proposal that passed gets to the comparison. When no run is usable, the unit ends as a unit with one failed run does. A failed check on the item comes before a failed model call, and a refused key comes last, because it writes nothing on the item.

### D3: One model call compares, and code checks its answer
The comparison is one call of the task `refine_review` before the review. It gets the issue, each proposal and what holds each back, and it answers with the number of a run. An answer that names no usable run is a failed call of the step `judge`. `publish` takes the proposal from `state/`, so `judge` gives only the number.

### D4: A late run
A thread cannot be stopped. After 1,800 s the phase takes the runs that ended, and an open run counts as a failure of the class `timeout` with the tokens that it has so far. The phase writes each output file itself, so a late run writes none. A timer ends the process 30 s after the result when a thread still holds it. The line then has `late_runs`.

### D5: One slot for each Workflow
The runs of a Workflow hold one slot of the lane `refine` together. A test holds the slots times the runs at 2, the present number of refine model calls at one time.

## Risks
- The container `agent` holds the context of each run in memory. The old container of all phases had a peak of 1,185 MiB with a limit of 2 GiB. #8396 measures `agent` before a person sets the value 2.
