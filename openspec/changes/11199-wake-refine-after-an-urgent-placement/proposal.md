# Proposal

## Why

A new P0 or P1 item that intake places waits until the interval of the row `alternatives` (239 minutes, or 20 minutes while a backlog of unchecked items exists) and then until the interval of the row `refine`, although two requirements of `openspec/specs/roadmap-scoped-updates/spec.md` demand the two wakes (#11199). No code puts the internal keys `urgent_placed` and `urgent_checked` into the batch of a round, the row `intake` only creates the `roadmap-intake` Workflow and returns an empty outcome, and nothing reads the `placed_urgent` field of the unit report.

## What Changes

- A round gives a row the internal key `("internal", "roadmap", "urgent_placed")` when the roadmap store holds an open P0 or P1 item with no check, not in the retry delay of a failed check, whose last Priority label event is at least 600 seconds old or that has none, while the check is on, and the row `alternatives` has not succeeded at or after the time that the item became eligible. That gives the key once for each rise of the condition; a check unit in flight wakes the row no more. The row `alternatives` then runs in that round with its fast lane, also before its interval. The sweep already runs every 5 minutes, so the settle time of 10 minutes decides the tick at which the row runs.
- A round gives the row `refine` the internal key `("internal", "roadmap", "urgent_checked")` when the store holds an open P0 or P1 item whose alternatives check was written after the read time that refine recorded on it, or that has no read time, and the check was written after the last success of the row `refine`. That gives the key once for each rise of the condition: a refine unit in flight wakes the row no more. The row then runs before its interval.
- The wake comes from the store that the units write: the Priority label of the placed item, the check mark and the result time that the `roadmap-alternatives` pod writes into the issue body in one write, and the read time that the `roadmap-refine` pod writes. No webhook and no unit report carries it, so the Service needs no sender and no delivery of the App's own bot can carry the wake.
- Code deleted: `JobOutcome.placed_urgent` and `JobOutcome.checked_urgent`, `JobRow.cross_job_predicate`, `_refine_cross_job`, the `after_row` argument of `_execute_due_rows` and `run_due_jobs`, `_ignore_row`, `_waking_after`, `LaneWaker` with the `waker` argument of `create_service_app`, `IntakeStepReport.placed_urgent` with its JSON field, and `IntakeApplied.placed_urgent`.
- The spec requirements that describe the two unsent wakes change, and the three documents, the two comments of `src/devops_cli/config/constants.py` and the two sentences of the module docstring of `src/devops_cli/roadmap/run.py` that say that no code sends the key (#11199) describe the new wake.
- This is observable behavior of the Service: the rows `alternatives` and `refine` run at other times. The change carries a spec delta.

## Capabilities

### New Capabilities

None. The two wakes belong to the capability that already holds the wake requirements.

### Modified Capabilities

- `roadmap-scoped-updates`: the requirement "The check of an urgent item wakes the refine lane" and the requirement "A round where intake placed a P0 or a P1 item makes refine due" are removed. Two requirements take their place: "A settled urgent placement makes alternatives due" and "An unread urgent check makes refine due".
- `roadmap-alternatives/selection`: the requirement "A new P0 or P1 item has a fast lane" is removed and the requirement "A round with the urgent key takes only settled P0 and P1 items" takes its place. The selection stays the same, and the sentence about an outcome that says that the round checked an urgent item goes, because no round can say it.

## Impact

- `src/devops_cli/roadmap/run.py` (the derived batch of a round, the dead wake code, and the module docstring).
- `src/devops_cli/roadmap/alternatives.py` (`fast_lane_due`), `src/devops_cli/roadmap/refine/refine.py` (`urgent_check_unread`), `src/devops_cli/roadmap/steps/intake.py` and `src/devops_cli/roadmap/intake/intake.py` (the deleted `placed_urgent` fields), `src/devops_cli/server/service.py` (`LaneWaker` removed), `src/devops_cli/config/constants.py` (the comments of the two keys).
- Tests: `tests/roadmap/test_roadmap_urgent_wake.py` (new), `tests/roadmap/test_roadmap_run_webhook_keys.py`, `tests/roadmap/test_roadmap_run_due_table.py`, `tests/roadmap/test_roadmap_run_intake_row.py`, `tests/roadmap/test_roadmap_alternatives_urgent.py`, `tests/roadmap/test_roadmap_alternatives.py`, `tests/roadmap/intake/test_roadmap_intake_urgent_placement.py`, `tests/roadmap/intake/test_roadmap_intake_item_changed.py`, `tests/roadmap/test_roadmap_other_rows_item_left.py`, `tests/support/roadmap_run.py`.
- Documents: `docs/CLUSTER.md` (items 14 and 17), `docs/roadmap/alternatives.md`, `docs/roadmap/jobs.md`.
- Cost in GitHub requests: one read of the open items at a round, which the sweep already makes for its orphan check, and at each tick one visibility read while an eligible P0 or P1 item has no check and is not in the retry delay, with one read of label events for each such item while the check is on. No new dependency, no manifest and no cluster change.

## Feasibility

**Premise verdict:** holds

The premise holds in the tree as the issue states it: the `roadmap-intake` pod places a candidate, and the row `intake` only submits that pod. The probes below ran on the checkout at commit `a9ecf01e0` (`git --version` 2.55.0, `openspec --version` 2.4.2):

- `git grep -n "CONST_ROADMAP_URGENT_PLACED_KEY\|CONST_ROADMAP_URGENT_CHECKED_KEY" -- src/` gives 9 lines: the two definitions (`src/devops_cli/config/constants.py:4557`, `:4564`), the two rows that declare them (`:4576`, `:4600`), their two imports and the fast-lane read in the alternatives adapter (`src/devops_cli/roadmap/run.py:94`, `:95`, `:931`), the docstring at `run.py:926`, and one call `wake(repo, CONST_ROADMAP_URGENT_CHECKED_KEY)` inside `_waking_after` (`run.py:2289`). No line sends a key.
- `git grep -n "_waking_after" -- src/ tests/` gives 1 line, the definition at `src/devops_cli/roadmap/run.py:2279`. It has no caller, so `run_due_jobs(..., after_row=...)` is never given a hook.
- `git grep -n "cross_job_predicate\|_refine_cross_job" -- src/` gives 7 lines, all in `src/devops_cli/roadmap/run.py` (262, 663, 1302, 1527, 1528, 1881, 2074), and no test. The only reader of `JobOutcome.placed_urgent` is `_refine_cross_job` (`run.py:666`), and `_run_intake_adapter` (`run.py:669`) returns `JobOutcome()` (`run.py:699`), so the predicate is false in every round.
- `git grep -n "placed_urgent" -- src/` gives 11 lines. The intake step writes `IntakeStepReport.placed_urgent` (`src/devops_cli/roadmap/steps/intake.py:55`, `:66`, `:193`, `:199`) and `JobOutcome.placed_urgent` exists at `run.py:228`; no line outside those files reads either.
- `git grep -n "checked_urgent" -- src/` gives 3 lines: its docstring (`run.py:224`), the field (`run.py:229`), and its one reader inside `_waking_after` (`run.py:2288`). The alternatives row writes no check: it submits one `roadmap-alternatives` Workflow for each item (`tests/roadmap/test_roadmap_alternatives_urgent.py:135` asserts that the outcome holds `checked_urgent is False`).
- `src/devops_cli/roadmap/run.py:2214` builds the batch of a round from the webhook batch only, and `src/devops_cli/commands/roadmap_jobs.py:1639` gives each sweep row the batch of `row_batch` (`src/devops_cli/roadmap/sweep.py:386`), which holds one webhook or poll key. `run_due_jobs` already reads `schedule.json` at `run.py:2209`, which holds the last success of the row `alternatives`, so the one-wake condition needs no new read.
- The Service has no lane code: `git grep -n "def service_lanes" -- src/` prints nothing, so `LaneWaker` (`src/devops_cli/server/service.py:433`) has no round to wake.
- The check runs at the settle time from the item itself: `_priority_settled` (`src/devops_cli/roadmap/alternatives.py:947`) reads the label events of the issue, and `_fast_lane` (`alternatives.py:967`) takes the P0 and P1 items whose last Priority event is at least `CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS` (600) old.
- The three marks that the wake reads live in the issue body: `GitHubRoadmapStore.set_marks` edits the issue body (`src/devops_cli/roadmap/stores/github_store.py:1591`), so a listing read of a round holds `alternatives.checked_at`, `alternatives.job_result` and `refine.read_at` in `Item.job_record`. `alternatives.checked_at` is the start of the check (`src/devops_cli/roadmap/alternatives_phases.py:548`, `:1088`), and the `time` of `alternatives.job_result` is the time of the write (`write_check_in_end`, `src/devops_cli/roadmap/checkout.py:322`).

The check of the alternatives row is off for a private repository and for no search provider (`web_search_of` in `src/devops_cli/roadmap/refine/refine.py:1536`); the wake uses the same condition, so a repository with the check off wakes no row.

## Existing Tool Considered

No open tool or library sends the wake. The searches of the alternatives check on this item found no such tool, and the need is internal: a round of the project's own roadmap Service decides which of its rows runs. The change therefore uses the row batch that the repository already has (`JobRow.batch_keys`, `_batch_matches`), and it adds one function in `run.py` plus two small predicates next to the code that owns each condition. Written cost: about 15k tokens to write, keep and fix until it matches a tool, and under 1 day of elapsed time; the alternative of an external scheduler would still need the same two predicates, because only the store holds the state that decides the wake. Internal code deleted: the dead wake path listed under What Changes, which is about 60 lines of source and 6 test lines.
