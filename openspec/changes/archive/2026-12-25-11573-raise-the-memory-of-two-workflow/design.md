# Design: #11573

## Context

The 7-day maximum comes from `max_over_time(container_memory_working_set_bytes{namespace="devops",container="main"}[7d])`, with the ended pods.

## Decisions

1. **Request and limit are equal.** The rule sets both to one value, so the scheduler reserves what the step can use, and a peak does not take memory that another pod asked for.
2. **Only a step with a measurement changes.** `version-review` ran in no pod of the 7 days. A size without a measurement is a guess.

## Risks

- **The use grows with the open items.** `metrics` reads all rows of the roadmap. A second read 7 days after the release must show a maximum below 85 % of the new limit (requirement "Pending an agent after the release of the two sizes").
