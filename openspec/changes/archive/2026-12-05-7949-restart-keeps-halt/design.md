# Design

## Decisions

- Mirror the wording and state items already established in step 11 (`docs/CLUSTER.md:54`) by replacing `clears` with `keeps` in the Stop switch sentence (`A restart keeps the halt, the hourly budget and the count of failed rounds.`).

## Rejected alternatives

- Deleting the Stop switch sentence completely: rejected because operators need an explicit warning that restarting the pod does not clear a persisted halt.
- Adding a cross-reference instead of stating the rule: rejected because one direct sentence prevents misreading during an incident.
