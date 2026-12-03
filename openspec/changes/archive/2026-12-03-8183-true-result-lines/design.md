# Design

## Decisions

- A line names what occurred. No line changes a decision of a job.
- The stop line of the watch row is a `stopped` line of `implement`. The report reads it by the name `row=watch`, so a stop takes the place of the `drafted` line of the same pull request, and no delivery counts twice.
- A refused key says nothing about the item, so the refine round writes nothing to it.
- The failure class goes through `outcome.json` as a value of its own, and `publish` checks it against `FailureClass`. The reason holds the last message of the agent, which no classifier reads.
- A fix-checks Job with no result line gets the class of its end with `classify_failure`, as the implement report does. An `error` end is a fault of the job and keeps no class.
- One agent run is one plan call. The first-pass rule allows one plan call.
- The tool call line of the stage agent uses the message of the implement agent and holds no argument and no output.

## Rejected alternatives

- Count the stop line as a new job. The grade would count the delivery in two jobs.
- Write the request count as `model_calls` on the stage line. It needs a field of `StageAttempt` in `stage.py`, which another issue changes.
