# Design

## Context

See `proposal.md` for why the two wakes are missing. The state that shapes the approach:

- One round of the roadmap jobs is one call of `run_due_jobs` (`src/devops_cli/roadmap/run.py:2177`). It builds the batch from the webhook batch at `run.py:2214`, then `_Poll.is_due(row)` decides each row from its interval, its first run and its `batch_keys` (`_batch_matches`, `run.py:1390`).
- The sweep runs every 5 minutes (`k8s/devops/cronworkflow-roadmap-sweep.yaml:14`, `*/5 * * * *`) and calls `run_due_jobs` for one row at a time with `table=(row,)` (`src/devops_cli/commands/roadmap_jobs.py:1636`, `:1639`), so a row gets one call per tick.
- The rows `intake`, `alternatives` and `refine` create pods and no longer do the work in the Service: `_run_intake_adapter` returns `JobOutcome()` (`run.py:699`) and `_run_alternatives_adapter` submits one `roadmap-alternatives` Workflow for each item (`run.py:922`). The pods write the state into the issue body (`GitHubRoadmapStore.set_marks`, `src/devops_cli/roadmap/stores/github_store.py:1591`), so a round reads it in `Item.job_record` from the listing.
- ADR 0049 forbids a due mark written by a job: one pure function decides due work, and the next sweep finds a lost trigger in 5 minutes. `LaneWaker` (`src/devops_cli/server/service.py:433`) and the `after_row` hook exist for a Service lane that no longer exists (`git grep -n "def service_lanes" -- src/` prints nothing).

## Goals / Non-Goals

**Goals:**

- A round gives a row the internal key `("internal", "roadmap", "urgent_placed")` or `("internal", "roadmap", "urgent_checked")` when the store shows the condition that the key stands for, so the row runs with no wait for its interval.
- Both keys keep one meaning in one place: the row that declares a key in its `batch_keys` is the only row that gets it.
- No state that no code sends stays in the source, specs or documents.

**Non-Goals:**

- No new store key, no new webhook, no sender in the Service, no lane and no scheduler.
- The settle time of 10 minutes, the fast-lane cap of 4 items and the selection of the items stay as they are: `_priority_settled` (`src/devops_cli/roadmap/alternatives.py:947`) and `_fast_lane` (`alternatives.py:967`) already hold them.
- The row `refine` still decides which items it takes (`_select_round` in `src/devops_cli/roadmap/refine/refine.py`): the wake makes the row due and changes no selection.

## Decisions

### The round derives the wake key from the store, and no one sends it

`_urgent_batch(rows, store, now)` in `run.py` returns the internal keys that `rows` declare and that the store shows. `run_due_jobs` merges it into `active_batch` before `_Poll` judges the rows, under the step label `StepName.LISTING` (`src/devops_cli/roadmap/failure.py:145`). The batch then reaches the row through the two exits that already exist: `_batch_matches` makes the row due, and the runner gets the batch, so `_run_alternatives_adapter` reads `fast=CONST_ROADMAP_URGENT_PLACED_KEY in batch` (`run.py:931`) and runs the fast lane.

Why here: the sweep gives a row no place other than its batch to say "you are due", and the batch is the only input that `_Poll` and the runners share. One change serves the sweep (one row per call) and the command `devops roadmap run` (the whole table), and the command line wakes the rows too, as the existing command line already does for webhook keys.

Proof that the wake falls at the settle time and not before: `_fast_lane` calls `_priority_settled` per item (`alternatives.py:980`), which compares the newest Priority label event against `CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS` = 600 (`src/devops_cli/config/constants.py:4572`). At the first tick after the placement the item is not settled, `_fast_lane` returns nothing, `_urgent_batch` returns no key, the row is not due, and no last success is written. The first tick at or after 10 minutes gives the key and the row runs. `fast_lane_due` therefore returns the truth of "a fast-lane round takes at least one item now", which is exactly the condition for the key.

### The refine key reads the check time and the refine read time

`urgent_check_unread(store)` in `src/devops_cli/roadmap/refine/refine.py` returns true when an open item of `CONST_ROADMAP_URGENT_PRIORITIES` holds `AlternativesRecordKey.CHECKED_AT` and its `RefineRecordKey.READ_AT` (`refine._read_at`, `refine.py:3890`) is missing or older than that time. `RefineRecordKey.READ_AT` is written by every refine round on each item it writes (`refine.py:7451`), so the predicate stops once refine has read the check. An item that waits on a person still holds the read time of the round that asked, so a checked item that refine set to `next_step=person` does not wake the row again.

Consequence: the row `refine` can run of the wake before its pod wrote the read time, which can submit the same unit name twice. `submit_refine_unit` names the unit from the item, the body hash and the blocker set, so the second create gets 409 and no second pod runs; this is the same protection that a second sweep tick has today.

### The check being off wakes no row

`fast_lane_due` returns false when `web_search_of(store).on` is false (`src/devops_cli/roadmap/refine/refine.py:1536`), the same condition under which `run_alternatives_round` writes no check. Without the guard, a private repository with any open P0 or P1 item would run the row and log the off reason at every tick (288 times a day). The visibility read happens only after an unchecked settled urgent item is found, so a round with no such item spends no request on it.

### The dead wake code goes

| Symbol | Where | Decision |
| --- | --- | --- |
| `JobOutcome.placed_urgent`, `JobOutcome.checked_urgent` | `run.py:228`, `:229` | removed: the row `intake` places nothing and the row `alternatives` writes no check |
| `JobRow.cross_job_predicate`, `_refine_cross_job` | `run.py:262`, `:663`, `:1302`, `:1527`, `:1528`, `:1881`, `:2074` | removed: its only user is `_refine_cross_job`, false in every round |
| `after_row`, `_ignore_row`, `_waking_after` | `run.py:2026`, `:2046`, `:2148`, `:2191`, `:2270`, `:2279` | removed: no caller passes `after_row`, and `_waking_after` returns `None` from every caller |
| `LaneWaker`, the `waker` argument | `src/devops_cli/server/service.py:433`, `:1032`, `:1081` | removed: no lane exists, so nothing calls `wake` |
| `IntakeStepReport.placed_urgent` and its JSON field | `src/devops_cli/roadmap/steps/intake.py:55`, `:66`, `:193`, `:199` | removed: no reader, and the field is in no document |
| `IntakeApplied.placed_urgent` | `src/devops_cli/roadmap/intake/intake.py:571`, `:576`, `:2109`, `:2232`, `:2402` | removed: its only reader is the deleted report field |

`CONST_ROADMAP_URGENT_PLACED_KEY` and `CONST_ROADMAP_URGENT_CHECKED_KEY` stay: they still name the two keys, and after this change each has a sender (`_urgent_batch`) and readers (`_batch_matches`, the fast-lane read at `run.py:931`).

### Documents and comments describe the wake that exists

The constants comments (`constants.py:4555`, `:4562`, `:4593`) say "No code sends the key (#11199)". They and the three sentences in `docs/CLUSTER.md` (items 14 and 17), `docs/roadmap/alternatives.md` and `docs/roadmap/jobs.md` say how the sweep gives the key. The other hits of `11199` are three files of the archived change `11132-webhook-rows-due`, which stay as history.

## Rejected alternatives

- **Have the `roadmap-intake` pod write a signal key in Valkey and the sweep read it.** Rejected: that is a due mark written by a job, which the record of the project forbids (`docs/adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md`), and the pod cannot create a sweep either (ADR 0049: only the router and the sweep create units). The store already holds the same fact as the Priority label of the placed item, and `_fast_lane` reads it.
- **Have the row `intake` read the result of the unit.** Rejected: the unit ends after the round that submitted it, and the intake template's `counts` output reads `/tmp/counts.json` (`k8s/devops/workflowtemplate-roadmap-intake.yaml:201`), a file that `run_intake_step` never writes (`git grep -n "counts.json" -- src/devops_cli/roadmap/steps/` prints nothing).
- **Restore a Service lane with `LaneWaker` to enqueue the two keys when a pod reports.** Rejected: the Service runs no lane (`git grep -n "def service_lanes" -- src/` prints nothing), and it would add a third writer of the state that the store already holds, with a second path that can lose a key.
- **Wake `refine` from the label webhook of the bot.** Rejected: the consumer creates nothing for a delivery of the App's own bot (`openspec/specs/roadmap-scoped-updates/spec.md`, requirement "An issues delivery creates the intake unit, and another event creates a sweep"), and the check writes no label.
- **Compare the check time with the last success of the row `refine` instead of the read time of the item.** Rejected: a round that is suspended by the failure ledger writes no success, and a row that ran but took no item would swallow the wake. The read time on the item names exactly "refine has not read this check".

## Risks / Trade-offs

- [The alternatives row now runs at a sweep tick while a settled unchecked P0 or P1 item exists.] → The round submits the check unit and the item stops being unchecked; a failed check puts the item into the retry delay, which the fast lane excludes (`_in_retry_delay`, `alternatives.py:914`). The cost is at most 4 reads of label events per tick while such an item exists.
- [The refine row can run once more before its pod writes the read time.] → The unit name is deterministic, so the second create gets 409; the extra run spends one clone read and no model call.
- [A round now reads the open items even when no row is due.] → The sweep already lists the open items for its orphan check (`commands/roadmap_jobs.py:1631`) and keeps one listing per sweep; the command line pays one listing read per run.
- [Existing tests whose store holds a settled unchecked urgent item, or an urgent check with no read time, now run one more row.] → The task list updates the affected fixtures in the group that changes the round.

## Open Questions

None.
