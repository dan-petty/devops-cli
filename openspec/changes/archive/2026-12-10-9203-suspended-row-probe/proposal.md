# Proposal: #9203

## Why
A suspended row of a lane that reads no change runs one failed round each hour. The input of such a round holds the hour of the round (#2757), so the digest rule never keeps the row suspended and `retry_after` (#4065) never ends a wait. Each suspended row spends one failed round, one Job and one model call each hour, not one probe round at its retry time.

## What Changes
- A poll round no longer adds the hour to the input of a row. The input holds the change stamps and the push time only.
- A suspended row of each lane runs one probe round at its retry time, and the digest rule keeps it suspended before that time.
- A webhook, a comment or a changed listing stay a new input and run the row at once.

## Capabilities
- Modified: `roadmap-service-limits` (requirement "A new input and an old record keep the digest rule").

## Impact
- At deploy, the input of each such row changes once, so the failure count of the row restarts from 1.
- A row with the class `parser` or `plan_unreadable` probes each 6 hours, a row with the class `ci_infra` each hour.
- Entries with no retry time come from before #4065 and stay suspended on the same input.

## Feasibility
The test `test_a_row_of_a_lane_with_no_due_rule_runs_one_probe_round_at_its_retry_time_not_each_hour` fails on `main` with `(6, 8, 9, 11)` for the expected `(6, 6, 7, 7)`, and passes with the change.

## Existing Tool Considered
None applies: the input digest and `FailureLedger` are project code. The change removes one term from the digest and adds no code.
