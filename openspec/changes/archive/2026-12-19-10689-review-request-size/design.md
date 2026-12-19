# Design

## Decisions
- Wrap `run_review` in `attempt_context()` and keep its body in `_run_review`. The ledger already records each gateway call there.
- A line with no recorded call has no new key.

## Rejected alternatives
- Put the fields on `ReviewReply`: the ledger has the data, so no second path is needed.
