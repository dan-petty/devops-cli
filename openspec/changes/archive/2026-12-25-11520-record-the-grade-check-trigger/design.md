# Design

## Decisions

- **The marker `v2` holds `trigger=`.** The value is `drop`, `grade_100`, or the resource. An edit keeps it, because the grade can change while the cause stays.
- **A marker with no trigger is no efficiency issue.** It reads as `grade_100` at grade `100` and as `drop` at each other grade, so the rules of before apply to it, and the next edit writes the trigger. No such issue exists (proposal, Feasibility), so the step does not guess the trigger from the title.
- **Three answers for a limit.** `HistoryBaseline.over_limit` gives over, not over, or None when the records do not say it. The recorded signal is 0 also for a week with no success (`(0 * ...:p90_28d)` in `k8s/devops/monitoring/prometheus-rules-values.yaml`), so a signal of 0 with no 7-day median proves nothing. Only "not over" closes an issue or ends the cover of a closed one.
- **The daily checks hold the state.** The step already builds 14 daily checks from Loki. `query_range` with a step of 1 day gives the records at the same times, so no run writes a state.
- **The last check before the close counts.** The step closes an issue on a check that finds the median under its limit, and GitHub sets the close time some seconds after that check. Without this check, a rise in the next 24 hours files no issue.
- **A closed efficiency issue is no check of the measure.** Its marker can hold grade `100`, when the workflow came to that grade while the issue was open. It then does not stop the issue for grade `100` (#11399).
- **`too few` closes an efficiency issue only with a baseline.** A run with no baseline changes no such issue. A workflow with lines in the last 28 days has a recorded baseline, so the next run that reads Prometheus closes it.

## Rejected alternatives

- **A new field in the marker `v1`.** The pattern of `v1` has no such field, and the number of the form says which fields the step wrote.
- **A mark in the body of the closed issue when the median falls.** It adds a write to a closed issue and a state that Prometheus already holds.
- **No new issue while a closed one exists.** A median that falls and rises again would never file an issue.
