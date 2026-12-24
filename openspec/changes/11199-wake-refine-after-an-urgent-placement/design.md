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

`_urgent_batch(rows, store, now, schedule)` in `run.py` returns the internal keys that `rows` declare and that the store shows. The argument `schedule` holds the last success of each row, which `run_due_jobs` reads before it builds the batch (`run.py:2209`). `run_due_jobs` merges the keys into `active_batch` before `_Poll` judges the rows, under the step label `StepName.LISTING` (`src/devops_cli/roadmap/failure.py:145`). The batch then reaches the row through the two exits that already exist: `_batch_matches` makes the row due, and the runner gets the batch, so `_run_alternatives_adapter` reads `fast=CONST_ROADMAP_URGENT_PLACED_KEY in batch` (`run.py:931`) and runs the fast lane.

Why here: the sweep gives a row no place other than its batch to say "you are due", and the batch is the only input that `_Poll` and the runners share. One change serves the sweep (one row per call) and the command `devops roadmap run` (the whole table), and the command line wakes the rows too, as the existing command line already does for webhook keys.

### The wake fires once for each rise of the condition

`fast_lane_due(store, *, now, last_success, retry_days)` takes the eligible P0 and P1 items with no check that are not in the retry delay. It compares the eligibility time of each with `now` and with `last_success`, the last success of the row `alternatives`. The eligibility time is the later of two times: the newest Priority label event plus 600 seconds, and, for an item whose check failed, the end of its retry delay (the failure time plus `retry_days` days). An item with one of the two uses that one, and an item with neither uses its creation time. An item with none of the three times does not count: no last success could be later than its time, so it would wake the row at each tick. The row takes it at its interval. The later time counts, because a person can raise the priority after the retry delay ended: with the end of the delay alone, a last success after it hides the new label, and the item waits for the interval of the row. The predicate counts an item only when that time is not after `now`, and when `last_success` is None or earlier than that time. It reads the label events of an item once. An item whose read says that it is no issue of the repository now (`GitHubNotAnIssueError`) does not count, as in `_priority_settled` (#7337).

Thus the key fires once for each rise of the condition. Proof that the wake falls at the settle time and not before: the eligibility time is never before the newest Priority label event plus `CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS` = 600 (`src/devops_cli/config/constants.py:4572`), and the predicate counts no item before that time. `_fast_lane` compares the same event with the same constant (`_priority_settled`, called at `alternatives.py:980`), so the round takes the item. At the first tick after the placement the item is not settled, so `_urgent_batch` gives no key, the row is not due, and no last success is written. The first tick at or after 10 minutes gives the key and the row runs with the fast lane.

The round submits the check unit and records its success at that time. The next tick sees a last success at or after the item's eligibility time, so the key stays off while the check unit is in flight. The item is still unchecked, but it wakes no row again. When the pod writes the check, the item is no longer unchecked. When the check fails, the failure mark starts the retry delay, and the end of that delay is a new eligibility time after the last success. A check unit that ends without a check or a failure mark is not woken again; the next run of the row at its interval (20 minutes while an unchecked item exists) takes the item and replaces the ended unit.

The fast lane takes at most `CONST_ROADMAP_ALTERNATIVES_FAST_LIMIT` (4) items in one round. When more urgent items are eligible, the other items wait for the next run of the row, which is 20 minutes while an unchecked item exists.

### The refine key reads the write time of the check, the refine read time and the last success of the row

`urgent_check_unread(store, *, last_success)` in `src/devops_cli/roadmap/refine/refine.py` returns true when an open item of `CONST_ROADMAP_URGENT_PRIORITIES` holds `AlternativesRecordKey.CHECKED_AT`, and the time C at which the check was written is later than the `RefineRecordKey.READ_AT` of the item (`refine._read_at`, `refine.py:3890`) when it holds one, and later than `last_success`, the last success of the row `refine`, when the row has one. `RefineRecordKey.READ_AT` is written by every refine round on each item it writes (`refine.py:7451`), so the predicate stops once refine has read the check. An item that waits on a person still holds the read time of the round that asked, so a checked item that refine set to `next_step=person` does not wake the row again.

C is the later of `CHECKED_AT` and the `time` of `AlternativesRecordKey.JOB_RESULT` (`CheckoutResult`, `src/devops_cli/roadmap/checkout.py:138`) when its `result` is in `SUCCESS_RESULTS[RoadmapJob.ALTERNATIVES]` (`src/devops_cli/roadmap/job_result.py:184`). `CHECKED_AT` alone is the start of the check: `prepare_alternatives` takes it before the model call (`src/devops_cli/roadmap/alternatives_phases.py:548`), and `publish_alternatives` writes it minutes later (`alternatives_phases.py:1088`). The record of #11199 holds `checked_at` 18:39:54 and the result time 18:43:32. `write_check_in_end` (`checkout.py:322`) puts the check and the result time into one write, so the result time is the time of the write. With the start time, a refine round that succeeds between the two times sees no check and hides it. A refine unit that records its wait for the check in that window (`alternatives_wait`, `refine.py:5883`) also hides it, with its read time.

`last_success` is the guard against a second round of the wake. The pod writes the read time into the issue body after the row created its unit, so the read time stays missing between the wake and that write. `_execute_due_rows` records the success of that round at the round's time (`run.py:2121`), and the next tick finds a last success at or after C, so the key stays off while the unit of the check is in flight. A round that ran before the pod wrote the check, also while the check ran, holds a last success older than C, so the check still wakes the row at its first tick.

### The check being off wakes no row

`fast_lane_due` returns false when `web_search_of(store).on` is false (`src/devops_cli/roadmap/refine/refine.py:1536`), the same condition under which `run_alternatives_round` writes no check. Without the guard, a private repository with any open P0 or P1 item would run the row and log the off reason at every tick (288 times a day). The visibility read happens only when an eligible P0 or P1 item has no check and is not in the retry delay, and before any read of label events. Thus a round with no such item spends no request, and a repository with the check off reads no label events.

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

The constants comments (`constants.py:4555`, `:4563`) and two sentences of the module docstring of `run.py` (`:29`, `:43`) say that no code sends the key (#11199). They and the sentences in `docs/CLUSTER.md` (items 14 and 17), `docs/roadmap/alternatives.md` and `docs/roadmap/jobs.md` say how the sweep gives the key. The other hits of `11199` are three files of the archived change `11132-webhook-rows-due`, which stay as history.

## Rejected alternatives

- **Have the `roadmap-intake` pod write a signal key in Valkey and the sweep read it.** Rejected: that is a due mark written by a job, which the record of the project forbids (`docs/adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md`), and the pod cannot create a sweep either (ADR 0049: only the router and the sweep create units). The store already holds the same fact as the Priority label of the placed item, and `_fast_lane` reads it.
- **Have the row `intake` read the result of the unit.** Rejected: the unit ends after the round that submitted it, and the intake template's `counts` output reads `/tmp/counts.json` (`k8s/devops/workflowtemplate-roadmap-intake.yaml:201`), a file that `run_intake_step` never writes (`git grep -n "counts.json" -- src/devops_cli/roadmap/steps/` prints nothing).
- **Restore a Service lane with `LaneWaker` to enqueue the two keys when a pod reports.** Rejected: the Service runs no lane (`git grep -n "def service_lanes" -- src/` prints nothing), and it would add a third writer of the state that the store already holds, with a second path that can lose a key.
- **Wake `refine` from the label webhook of the bot.** Rejected: the consumer creates nothing for a delivery of the App's own bot (`openspec/specs/roadmap-scoped-updates/spec.md`, requirement "An issues delivery creates the intake unit, and another event creates a sweep"), and the check writes no label.
- **Compare the write time of the check with the last success of the row `refine` alone, with no read time of the item.** Rejected: a round that is suspended by the failure ledger writes no success, so the key would stay on at each tick of the suspension. The read time on the item names exactly "refine has not read this check"; the last success is the guard against a second round, and the predicate reads both. The row `alternatives` differs: its eligibility time comes from the item itself, and a round that succeeded at or after that time took the item or submitted its check unit.
- **Read the running `roadmap-alternatives` Workflows in the round to exclude an item with an in-flight unit.** Rejected: that makes the due decision depend on the cluster API and adds a cluster failure path to each round that holds an urgent item. The last success of the row already shows that a round ran after the item became eligible, and `schedule.json` is an input that `run_due_jobs` reads (`run.py:2209`).

## Risks / Trade-offs

- [The alternatives row runs at the settle tick while a settled unchecked P0 or P1 item exists.] → The round submits the check unit and records its success. While that unit runs, the item has no check, but the row's last success is at or after the item's eligibility time, so the key stays off and the row does not run again. When the unit ends without a check or a failure mark, the row's 20-minute backlog interval takes the item again and the round replaces the ended unit. A failed check puts the item into the retry delay, which the fast lane excludes (`_in_retry_delay`, `alternatives.py:914`), and the end of that delay fires the key again. The cost at each tick is one visibility read while an eligible P0 or P1 item has no check and is not in the retry delay, and one read of label events for each such item while the check is on.
- [A refine round that takes no item spends the wake of the check.] → The round records its success, so the key stays off while the item holds no read time. The next run of the row at its interval reads the check, so the check waits for that interval and wakes no further tick.
- [A round now reads the open items even when no row is due.] → The sweep already lists the open items for its orphan check (`commands/roadmap_jobs.py:1631`) and keeps one listing per sweep; the command line pays one listing read per run.
- [Existing tests whose store holds a settled unchecked urgent item, or an urgent check with no read time, now run one more row.] → The task list updates the affected fixtures in the group that changes the round.

## Open Questions

None.
