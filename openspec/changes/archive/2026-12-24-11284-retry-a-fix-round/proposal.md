# Proposal: #11284

## Why

A fix round that the model gateway ended stops the item, and a person cannot start it again (#11284). The fix-checks Job then ends with the result `failed` and the class `provider`. The watch row reads each result line as the end of the unit, so it starts no next attempt, and it stops the item with the text "the last fix changed nothing". The comment `implement: retry` clears the stop, but the ended round stays in the item record, so the next round stops the same head again. On 2026-12-24 this stopped the pull requests of #11126 and #11266.

## What Changes

- One rule, `is_lost`, says that a fix round did not judge the work: its Job left no result line, or it `failed` with a class whose action in `ACTION_BY_CLASS` is `retry`.
- The watch row gives a lost round the next attempt, with the number of attempts and the wait of the outcome `none`.
- The step writes no end of a lost round, so the next attempt runs on the same head and check.
- The unit record keeps the failure class, and the step records the class of a round that ended in `fix_checks.failure`.
- A stop after a fix round has the class of that round, and its text says so.
- `implement: retry` starts the count of attempts of each ended fix-checks unit again. The watch row owns a draft with a failed check again after it, on the same head and on each new one, so the end of the last unit stops the item again.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-fix-checks`: a lost round gets the next attempt and writes no end, and the unit record keeps the class.
- `roadmap-watch-row`: a stop after a fix round names the class of the last round, and a retry gives a draft with a failed check back to the row.
- `roadmap-implement-job/stops`: a retry of a person gives the same head a new fix round.

## Impact

- Source: `src/devops_cli/roadmap/fix_checks_row.py`, `steps/fix_checks.py`, `steps/fix_checks_phases.py`, `stop_clear.py`, `watch_row.py` and `stores/store.py`, and the messages.
- A fault of the model gateway of some hours costs up to `roadmap.implement.continuations_per_item` more Jobs for each head, and no work of a person.
- An item record of an earlier release has no class, and the watch row reads it as before.
- No setting, command, metric, label or manifest changes.

## Feasibility

**Premise verdict:** holds

Confirmed on `origin/main` `87e8cf23b`:

- The fix Job of the pull request of #11266 wrote `"result": "failed"` and `"class": "provider"` after 0 tokens, because the gateway refused the connection. The item record then held `fix_checks.result` as `failed`, attempt 1 of the unit with the outcome `failed`, and the class `no_change_in_fix` for the stop. The Job of #11126 ended in the same way after 3,703,106 tokens, because of a rate limit.
- A test ran the watch row on the code of `main` with such a Job. The item was Blocked at the next round with one Job. After `implement: retry` the record still held the end of the round, the row stopped the same head again, and the cluster still held one Job after 25 hours.
- In the 7 days before 2026-12-24, 25 fix rounds wrote a result line: 21 `repaired`, 2 `stopped` and 2 `failed`. The class of the 2 `failed` rounds was `provider`.

## Existing Tool Considered

No open tool knows if a round of this repository judged the work. A retry of Kubernetes (`backoffLimit`) starts the same pod again, and rule RL4 of `docs/SERVICE_PATTERNS.md` refuses it, because `publish` can write to GitHub. The gateway already repeats a failed request, and these rounds failed after that. The change uses the next attempt that the watch row has for the outcome `none`, and the table `ACTION_BY_CLASS`. Cost to build: about 150 lines of source and no dependency.
