# Design

## Decisions

- Use the sizes of the implement runner for `agent-tmp` and `agent-home`. Both pods run the same agent with the same tools, and the runner values come from measured runs.

## Rejected alternatives

- Measure the stage agent first and set a smaller size. The eviction loses the Job and its log, so a measure needs more failed Jobs. The node storage cost of 8 Gi on a short Job is small.
