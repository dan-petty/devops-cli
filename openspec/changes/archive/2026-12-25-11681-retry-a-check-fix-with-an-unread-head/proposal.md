# Proposal

## Why

Issue #11681: before the row `watch` starts a check-fix Job, it reads the current head of the pull request. When GitHub does not answer, the row skips the Job as if the head moved, and the ledger entry keeps the failed-head backoff. The pull request then waits 30 minutes with no Job. #11665 corrects only a round that ends with an exception.

## What Changes

- `_current_pull_head` gives None only for a pull request that is not open. A failed read is an error, which the round logs. The round then goes on with the next pull request and leaves this one out of `settled`.
- The row `watch` removes `next_read_at` of each due pull request that is not in `settled`, also when the round ends with no exception.
- A pull request that is closed or whose head moved, and each due pull request of the mode `off`, is in `settled` and keeps its backoff.

The change fits one pull request with #11665, because it edits the same functions.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-watch-row`: the ledger keeps no failed-head backoff for a due check fix whose head GitHub did not give.

## Impact

- `src/devops_cli/roadmap/fix_checks_row.py`, `src/devops_cli/roadmap/watch_row.py` and their tests, and `docs/CLUSTER.md`.
- While GitHub does not give the head, the row reads the checks of that pull request in each round.
- No new dependency, setting or message. The change deletes no internal code.

## Feasibility

**Premise verdict:** holds

- `_current_pull_head` returned None for a `GitHubOperationError`, a `GitHubRateLimitError`, a `GitHubNotFoundError`, an `OSError` and a closed pull request, and `_run_fix_round` compared it with the head.
- The new test of two rounds fails before the change in the case of the failed read: the ledger holds `next_read_at` 30 minutes later.

## Existing Tool Considered

No tool applies: the change is a decision of the watch row of the project.
