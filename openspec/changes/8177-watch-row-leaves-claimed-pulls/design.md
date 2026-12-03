# Design

## Decisions

- **One predicate for the two fix units.** `_owner_holds(state)` is `state.stopped or state.claimed or bool(claim_labels(state.labels))`. `_failed_steps` and `_conflict_steps` return `()` when it holds. The predicate is the condition that `_conflict_steps` has at `src/devops_cli/roadmap/steps/watch.py:359`, so the two verdicts cannot differ on what a claim is.
- **The decision stays in the due-step function.** `watch_round` builds a `FixDue` only when `due_steps` holds `DueStep.FIX_CHECKS` (`src/devops_cli/roadmap/watch_row.py`), so no unit reaches the fix round and the row does not read the pull request again.
- **A claimed pull request gets no `stop` either.** `_delivery_draft` gives `False` for a claimed draft, so a claimed draft was never a delivery draft and got no `stop` before this change. The early return keeps that.

## Rejected alternatives

- **Refuse the unit in the fix round (`src/devops_cli/roadmap/fix_checks_row.py`).** Rejected: the round reads only `FixDue` values and holds no labels, so it needs a second read of the item for a fact that `WatchState.claimed` holds at `src/devops_cli/roadmap/watch_row.py:478`. The due-step function is the place of the selection rule (ADR 0021, section 8).
- **Change the result line of the refused Job to a neutral result.** Rejected: the Job still starts, clones and stops after about 33 seconds (34, 33 and 33 seconds in the 3 measured lines). The cause is the start, not the line.
- **Repeat the condition in `_failed_steps`.** Rejected: `src/devops_cli/roadmap/steps/watch.py:359` holds the same three-part condition, and two copies can drift apart, which is the cause of this defect.
