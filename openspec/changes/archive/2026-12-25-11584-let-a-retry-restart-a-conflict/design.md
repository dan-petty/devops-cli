# Design

## Context

See `proposal.md` - Why. Two functions meet at the watch row of a delivery draft that holds a conflict and a failed required check:

- `implement` leaves out a draft with a failed check (`src/devops_cli/roadmap/implement/implement.py:551-555,585-599`), so the draft is the row's (`watch_row.py:797-810`, `steps/watch.py:513-516`).
- The watch row starts `fix-conflict` only while `conflict_ended` is false (`steps/watch.py:513-516`). `conflict_unit_ended` reads the branch-versus-key condition, which is dead, and then `conflict_units_ended` (`fix_checks_row.py:429-446`). `implement: retry` calls `restart_marks`, which restarts only `fix_checks.units` (`steps/fix_checks.py:369-384`, `stop_clear.py:234-250`). Thus the fix-conflict unit stays ended and the row stops the item again.

The step writes `fix_conflict.key` as `f"{clone.base}:{status.head_sha}"` where `clone.base` is the base commit (`steps/fix_conflict_phases.py:226`, `phases/checkout.py:56-58,74`), while the watch row passes the branch `base_ref` (`watch_row.py:639-645`). The condition `record.get(FixConflictRecordKey.KEY) == f"{base}:{head}"` never matches the real record.

## Goals / Non-Goals

**Goals:**

- Restart an ended fix-conflict unit on `implement: retry`, as the retry restarts an ended fix-checks unit.
- Keep a resolved fix-conflict unit as it is.
- Make `conflict_unit_ended` read the unit record only, and delete the dead comparison.
- Give the stop after a second end the failure class of that round.

**Non-Goals:**

- Change the Job size, the wait, the attempt cap, or the caps on conflict rounds.
- Change mode `plan`, which writes no unit record.
- Change the fix-conflict step's key format or its stored `fix_conflict.result`.

## Decisions

- **`restart_marks` restarts both unit maps.** `restart_marks` (`steps/fix_checks.py:369-384`) keeps a fix-checks unit whose outcome is in `_PUSHED` and calls `UnitRecord.restarted` for each other unit. The change does the same for `FixConflictRecordKey.UNITS`: a unit whose outcome is in `_CONFLICT_RESOLVED_RESULTS` (`resolved`, `no_conflict`) stays, and each other unit becomes `unit.restarted()`. The return annotation becomes `dict[Any, str | None]` (or the union of both key enums) so mypy accepts both keys; `_marks` already uses `dict[Any, str | None]` (`stop_clear.py:234-250`).
- **`conflict_unit_ended` delegates to `conflict_units_ended`.** The branch-versus-key check and `_CONFLICT_ENDED_RESULTS` (`fix_checks_row.py:177-179,439-446`) go. The function returns `conflict_units_ended(record.get(FixConflictRecordKey.UNITS), pull, base, head, extra)` only. The record `fix_conflict.key` and `fix_conflict.result` stay written by the step for the round history, but no condition decides a unit end from them.
- **The watch row needs no new predicate.** After the retry writes `counted_from = attempt` and clears `failure`, `UnitRecord.goes_on` returns true (`fix_checks_row.py:249-257`), so `conflict_units_ended` is false and `due_steps` routes the delivery draft to `FIX_CONFLICT` (`steps/watch.py:513-516`). When the restarted unit ends with `none` and class `oom`, `is_lost` is false and `goes_on` is false, so `conflict_units_ended` is true and `_stop_cause` takes `last_conflict_failure` (`fix_checks_row.py:449-455`, `watch_row.py:921-926`).
- **Record the real key format.** `FixConflictRecordKey` docstring (`stores/store.py:592-601`) and the ADR 0021 marker row (`docs/adr/0021-...:211`) name `fix_conflict.key` as `<base commit>:<head>`, as `steps/fix_conflict_phases.py:226` writes it.

## Rejected alternatives

- **Compare `fix_conflict.key` with the base commit in `conflict_unit_ended`.** The watch row holds only `base_ref` (a branch name), so this needs the base commit SHA in the row or a new format contract. The unit record already holds the outcome, attempt and class (`fix_checks_row.py:429-446`; step `steps/fix_conflict_phases.py:226`). Evidence: `phases/checkout.py:56-58` records the base with `rev-parse`, and `watch_row.py:639-645` passes `base_ref`.
- **Keep the `fix_conflict.key` condition.** Evidence: the probe on the base prints `dead_key_only_main: False` and `dead_key_only_sha: True`, and the watch row passes `base_ref` (`watch_row.py:639-645`), so the condition never matches. Also `prepare` records `failed` before the agent runs (`steps/fix_conflict_phases.py:226-230`), so a matching key would report a live round as ended.
- **Add a separate retry path for fix-conflict units in `stop_clear.py`.** Evidence: `_marks` already calls `restart_marks` for the rule `retry` (`stop_clear.py:249-250`), and `UnitRecord.restarted` already clears the class and starts the count (`fix_checks_row.py:251-257`). A second path duplicates the rule and can drift.

## Risks / Trade-offs

- **Mode `plan` holds no unit record.** The watch row writes `fix_conflict.units` only in mode `on` (`fix_checks_row.py:629,693-694,858-860,942-957`), so a retry restart applies only where the record exists. Plan mode keeps its current behavior.
- **A resolved unit stays resolved.** A retry will not restart a head whose conflict unit resolved; if the head conflicts again, the new head is a new unit anyway. This keeps the ready path and the resolved marker intact, as for `_PUSHED` in `restart_marks`.

## Open Questions

None.
