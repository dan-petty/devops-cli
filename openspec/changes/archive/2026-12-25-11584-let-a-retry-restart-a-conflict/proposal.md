# Proposal

## Why

Issue #11584 reports that `implement: retry` does not restart a delivery draft that has a merge conflict and a failed required check on the same head. The implement row leaves out a draft with a failed check (`src/devops_cli/roadmap/implement/implement.py:551-555,585-599`), so the watch row owns it (`watch_row.py:797-810`). The retry starts the count of ended fix-checks units again (`steps/fix_checks.py:369-384`), but it changes no fix-conflict unit, so `conflict_unit_ended` still reports the conflict unit as ended and the watch row stops the item again instead of creating a fix-conflict Job. The retry instruction in the stop comment does not work, and a person must repair the branch.

## What Changes

- `restart_marks` starts each ended fix-conflict unit of the item again with `UnitRecord.restarted`, as it does for each fix-checks unit that pushed no repair. It keeps a fix-conflict unit that resolved (`resolved` or `no_conflict`).
- `conflict_unit_ended` decides from the fix-conflict unit record alone. The dead condition that compares `fix_conflict.key` with `<base branch>:<head>` goes; the step writes `<base commit>:<head>` (`steps/fix_conflict_phases.py:226`) and `_CONFLICT_ENDED_RESULTS` is deleted. The formats in `stores/store.py` and ADR 0021 name the base commit.
- A delivery draft with a conflict and a failed check gets one new fix-conflict Job after one `implement: retry`, and no second stop while that Job runs or waits. When the restarted unit ends again, the watch row stops the item again with the class of the last round.
- The source docstrings, `docs/ROADMAP_WORKFLOW.md` and `docs/CLUSTER.md` state that a retry restarts ended fix-conflict units too, and ADR 0021 records the new fact.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-job/stops`: a retry of a person restarts ended fix-conflict units and keeps a resolved one.
- `roadmap-fix-conflict`: a retry restarts an ended fix-conflict unit, a second end stops the item again with the last class, and the watch row decides the end from the unit record.
- `roadmap-watch-row`: a retry gives a conflict draft with a failed check back to the row and starts one new fix-conflict Job.

## Impact

- Code: `src/devops_cli/roadmap/steps/fix_checks.py` (`restart_marks`), `src/devops_cli/roadmap/fix_checks_row.py` (`conflict_unit_ended`, `_CONFLICT_ENDED_RESULTS` and the module text), `src/devops_cli/roadmap/stop_clear.py` (module text) and `src/devops_cli/roadmap/stores/store.py` (`FixConflictRecordKey` text).
- Tests: `tests/roadmap/test_roadmap_stop_clear.py`, `tests/roadmap/test_roadmap_fix_checks_row.py` and `tests/roadmap/test_roadmap_watch_row.py`.
- Documents: `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md` and `docs/adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md`.
- No new dependency, setting, command, metric, label or Job template. Mode `plan` keeps its behavior because it writes no unit record.

## Feasibility

**Premise verdict:** holds

Confirmed on 2026-12-25 in this checkout at `8309504cb` against `origin/main` `b0e6f4d96`, with `openspec --version` 2.4.1 and `uv run ruff --version` 0.17.8. The read-only snapshot lists #11584 open with label `status/ready`.

- A probe of the base prints `restart_marks_keys: ['fix_checks.units']` for a record that holds both `fix_checks.units` and `fix_conflict.units`, so a retry leaves an ended fix-conflict unit ended (`src/devops_cli/roadmap/steps/fix_checks.py:369-384`).
- The same probe prints `key_sha_base_main: True` from the unit record, `dead_key_only_main: False` and `dead_key_only_sha: True`. `conflict_unit_ended` compares `fix_conflict.key` with `f"{base}:{head}"` (`fix_checks_row.py:439-446`), the watch row passes the branch `base_ref` (`watch_row.py:639-645`), and the step writes `f"{clone.base}:{status.head_sha}"` where `clone.base` is the `rev-parse` of the default branch (`fix_conflict_phases.py:226`, `phases/checkout.py:56-58,74`). Thus that condition is never true for the value that the step writes.
- `restart_marks` restarts each `fix_checks.units` unit whose outcome is not in `_PUSHED` and keeps a pushed unit (`steps/fix_checks.py:369-384`); `_marks` runs it only for the rule `retry` (`stop_clear.py:234-250`).
- A delivery draft with a failed check is a retried draft (`watch_row.py:797-810`), the implement judge leaves it out (`implement.py:551-555,585-599`), and the conflict verdict routes a delivery draft to `STOP` when `conflict_ended` holds (`steps/watch.py:513-516`). On the base the retry keeps `conflict_ended` true, so no fix-conflict Job starts.
- `last_conflict_failure` reads the failure class of the unit record (`fix_checks_row.py:449-455`), and `_stop_cause` uses it for a conflict stop (`watch_row.py:921-926`), so a second end after the restart gives the class of the last round.

## Existing Tool Considered

The alternatives check in #11584 (2026-12-25) records the verdict `none` and names no tool. No open tool or library covers this project's retry rule for a fix-conflict unit. The change uses the existing `UnitRecord.restarted`, `restart_marks` and `conflict_units_ended` with no dependency. Written cost: about 5k-10k tokens to write, keep and fix, and under 1 hour elapsed. Internal code deleted: the unused `_CONFLICT_ENDED_RESULTS` table and the dead `fix_conflict.key` comparison in `conflict_unit_ended`.
