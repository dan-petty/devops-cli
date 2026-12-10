# Design

## Decisions
- Remove the hour from `_round_input` and the `reads_changes` argument that chose it. `_lane_reads_changes` stays, because `_fetch_filtered_changes` uses it.
- Keep the retry time of `FailureLedger` as the only source of a later probe: `RETRY_AFTER` of the failure class gives the time, and `FailureLedger.suspended` ends the wait at that time.
- Keep the push time in the input of a row with a push, so a push stays a new input.

## Rejected alternatives
- Raise the limit of failed rounds for these rows: it only delays the same loop.
- Keep the hour and skip the row in `run_due_jobs` while it is suspended: this adds a second rule on top of the digest rule.
