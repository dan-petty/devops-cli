# Design

## Decision

The round tells which pull requests it settled, and the watch row removes only `next_read_at` of the others. The poll was complete at that time, so its other marks, such as `pre_merge_head`, name steps that the row made.

A Job that the API server made before the stop signal is not in the settled set. Its pull request loses its backoff too, and the next round finds the Job that lives (`_starts`) or gets a 409 for its name. So it starts no second Job.

## Rejected alternatives

- Restore the entry from before the round (`_restore_due_fix_entries`), as after a stopped poll. It drops `pre_merge_head` too, so `_hold_pre_merge` reads the changed files and the gate again in each round while the cluster refuses the start. It also removes a new pull request from the ledger, and `test_a_kubernetes_or_configuration_error_of_the_fix_round_does_not_fail_the_row` (#6018) asserts that the entry is there.
- Remove the backoff of each due pull request. A pull request whose fix Job lives would then get a read of its checks in each round.
