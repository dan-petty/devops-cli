# Proposal

## Why

Issue #11665: a due `fix_checks` step can wait 30 minutes with no Job. The row `watch` writes its ledger after the poll, with the failed-head backoff of each due pull request, and starts the Jobs after that. When the cluster refuses a start, or a stop signal ends that round, each due pull request with no Job stays in the backoff, and the next rounds skip it. The change for #11633 covers only an exception in the poll.

## What Changes

- `run_fix_checks_round` names the due pull requests that it settled: those that it holds on purpose, because a fix Job lives or a try has to wait, and those whose Job it started.
- When an exception ends that round, the row `watch` removes `next_read_at` from the ledger entry of each other due pull request and writes the ledger again. A Kubernetes or a configuration error then gives an empty round, as before, and each other exception goes on.
- Tests run two rounds for a refused first and second start, and for a stop signal before, between and after the starts.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-watch-row`: the ledger keeps no failed-head backoff for a due check fix that got no Job.

## Impact

- `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/fix_checks_row.py` and their tests, and `docs/CLUSTER.md`.
- While the cluster refuses each start, the row reads the checks of such a pull request in each round, and not each 30 minutes. It sends no second comment and no second Job.
- No new dependency, setting or message. The change deletes no internal code.

## Feasibility

**Premise verdict:** holds

- `watch_round` writes the ledger in the `finally` of the poll, and calls `run_fix_checks_round` after that. `round_failed` takes the `KubernetesError` and changes no ledger entry.
- The new test fails on `origin/main` in each of its 5 cases: the ledger holds `next_read_at` 30 minutes later for the two pull requests.

## Existing Tool Considered

No tool applies: the change is the order of two writes in the watch row of the project.
