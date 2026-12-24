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
- No source, spec, help text or document describes a wake that no code sends.
- `devops roadmap run --dry-run` lists the reads that the two wakes add.

**Non-Goals:**

- No new store key, no new webhook, no sender in the Service, no lane and no scheduler.
- The settle time of 10 minutes, the fast-lane cap of 4 items, the intervals and the selection of the items stay as they are: `_priority_settled` (`src/devops_cli/roadmap/alternatives.py:947`) and `_fast_lane` (`alternatives.py:967`) already hold them.
- The row `refine` still decides which items it takes (`_select_round` in `src/devops_cli/roadmap/refine/refine.py`): the wake makes the row due and changes no selection.

## Decisions

### The round derives the wake key from the store, and no one sends it

`_urgent_batch(rows, store, now, schedule)` in `run.py` returns the internal keys that `rows` declare and that the store shows. The argument `schedule` holds the last success of each row, which `run_due_jobs` reads before it builds the batch (`run.py:2209`). When no row of `rows` declares one of the two keys, the function reads nothing. Else it reads `store.open_items()` one time and gives that list to both predicates, because a store with no incremental listing reads the `state=open` listing again at each call (`src/devops_cli/roadmap/stores/github_store.py:1385`). `run_due_jobs` merges the keys into `active_batch` before `_Poll` judges the rows, in the step scope of the row `round`. It opens no `_round_step`: `IncrementalListing.read` (`src/devops_cli/roadmap/stores/listing_snapshot.py:310`) already sends the `listing` sample of the read, as the requirement "Lane round steps emit child spans and histogram seconds" of `openspec/specs/roadmap-service-spans/spec.md` says. A step there counts that read two times and gives a sample for each row that reads nothing. The batch then reaches the row through the two exits that already exist: `_batch_matches` makes the row due, and the runner gets the batch, so `_run_alternatives_adapter` reads `fast=CONST_ROADMAP_URGENT_PLACED_KEY in batch` (`run.py:931`) and runs the fast lane.

Why here: the sweep gives a row no place other than its batch to say "you are due", and the batch is the only input that `_Poll` and the runners share. One change serves the sweep (one row per call) and the command `devops roadmap run` (the whole table), and the command line wakes the rows too, as the existing command line already does for webhook keys.

### The wake fires once for each rise of the condition

`fast_lane_due(store, items, *, now, last_success, retry_days)` counts only the items that the check can take: the P0 and P1 items of `items` that pass `_is_eligible` (`src/devops_cli/roadmap/alternatives.py:920`), hold no check and are not in the retry delay. `_is_eligible` is the rule of the selection: an open item, New or Ready, not claimed, of a trusted author, no tracker and no task. With another rule, a P1 item In Review with no check would start a fast round that takes no item. The predicate compares the eligibility time of each with `now` and with `last_success`, the last success of the row `alternatives`. The eligibility time is the later of two times: the newest Priority label event plus 600 seconds, and, for an item whose check failed, the end of its retry delay (the failure time plus `retry_days` days). An item with one of the two uses that one, and an item with neither uses its creation time. An item with none of the three times does not count: no last success could be later than its time, so it would wake the row at each tick. The row takes it at its interval. The later time counts, because a person can raise the priority after the retry delay ended: with the end of the delay alone, a last success after it hides the new label, and the item waits for the interval of the row. The predicate counts an item only when that time is not after `now`, and when `last_success` is None or earlier than that time. It reads the label events of an item once. An item whose read says that it is no issue of the repository now (`GitHubNotAnIssueError`) does not count, as in `_priority_settled` (#7337).

Thus the key fires once for each rise of the condition. Proof that the wake falls at the settle time and not before: the eligibility time is never before the newest Priority label event plus `CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS` = 600 (`src/devops_cli/config/constants.py:4572`), and the predicate counts no item before that time. `_fast_lane` compares the same event with the same constant (`_priority_settled`, called at `alternatives.py:980`), so the round takes the item. At each tick before the settle time, `_urgent_batch` gives no key. A normal round in that window writes a last success before the settle time, which hides no key (see the risks). The first tick at or after 10 minutes gives the key and the row runs with the fast lane.

The round submits the check unit and records its success at that time. The next tick sees a last success at or after the item's eligibility time, so the key stays off while the check unit is in flight. The item is still unchecked, but it wakes no row again. When the pod writes the check, the item is no longer unchecked. When the check fails, the failure mark starts the retry delay, and the end of that delay is a new eligibility time after the last success. A check unit that ends without a check or a failure mark is not woken again; the next run of the row at its interval takes the item and replaces the ended unit.

The interval of the row is 239 minutes by default (`DEFAULT_ROADMAP_ALTERNATIVES_INTERVAL_MINUTES`, `src/devops_cli/config/defaults.py:1009`), and `backlog_interval_minutes` is empty by default. In the cluster, the interval is 20 minutes while the last round counted an item with no check that the check can take (`k8s/devops/configmap.yaml:322`), and 239 minutes after.

The fast lane takes at most `CONST_ROADMAP_ALTERNATIVES_FAST_LIMIT` (4) items in one round. When more urgent items are eligible, the other items wait for the next run of the row at its interval.

### The refine key reads the write time of the check, the refine read time and the last success of the row

`urgent_check_unread(items, *, last_success)` in `src/devops_cli/roadmap/refine/refine.py` returns true when an open item of `CONST_ROADMAP_URGENT_PRIORITIES` holds `AlternativesRecordKey.CHECKED_AT`, and the time C at which the check was written is later than the `RefineRecordKey.READ_AT` of the item (`refine._read_at`, `refine.py:3890`) when it holds one, and later than `last_success`, the last success of the row `refine`, when the row has one. `RefineRecordKey.READ_AT` is written by every refine round on each item it writes (`refine.py:7451`), so the predicate stops once refine has read the check. An item that waits on a person still holds the read time of the round that asked, so a checked item that refine set to `next_step=person` does not wake the row again.

C is the later of `CHECKED_AT` and the `time` of `AlternativesRecordKey.JOB_RESULT` (`CheckoutResult`, `src/devops_cli/roadmap/checkout.py:138`) when its `result` is in `SUCCESS_RESULTS[RoadmapJob.ALTERNATIVES]` (`src/devops_cli/roadmap/job_result.py:184`). `CHECKED_AT` alone is the start of the check: `prepare_alternatives` takes it before the model call (`src/devops_cli/roadmap/alternatives_phases.py:548`), and `publish_alternatives` writes it minutes later (`alternatives_phases.py:1088`). The record of #11199 holds `checked_at` 18:39:54 and the result time 18:43:32. `write_check_in_end` (`checkout.py:322`) puts the check and the result time into one write, so the result time is the time of the write. With the start time, a refine round that succeeds between the two times sees no check and hides it. A refine unit that records its wait for the check in that window (`alternatives_wait`, `refine.py:5883`) also hides it, with its read time.

`last_success` is the guard against a second round of the wake. The pod writes the read time into the issue body after the row created its unit, so the read time stays missing between the wake and that write. `_execute_due_rows` records the success of that round at the round's time (`run.py:2121`), and the next tick finds a last success at or after C, so the key stays off while the unit of the check is in flight. A round that ran before the pod wrote the check, also while the check ran, holds a last success older than C, so the check still wakes the row at its first tick.

### A malformed value gives no key that reads it, and ends no round

Each predicate leaves out an item with a malformed value that it reads, logs a warning and judges the next item. `fast_lane_due` reads the time at `alternatives.failed_at`, and any value at `alternatives.checked_at` counts as a check for it. `urgent_check_unread` reads `alternatives.checked_at`, `alternatives.job_result` and `refine.read_at`. A malformed value that a predicate does not read changes nothing for its key. The row takes such an item at its interval, with its present selection. The predicates cannot use the answer None of the present readers alone: `_recorded_time` (`alternatives.py:893`) and `_read_at` give None for a malformed value too, and then the item reads as "no check", "no failed check" or "not read" and gives a key.

A person can edit the record, because it is in the issue body. With no guard, `CheckoutResult.model_validate_json` raises `ValidationError` in `run_due_jobs` before a row is judged. Then the row `refine` fails at each sweep, and `devops roadmap run` runs no row. A time with no zone is not malformed: `_recorded_time` returns it with `as_utc`, as `_read_at` does, because Python raises `TypeError` when it compares it with a time that has a zone.

### The check being off wakes no row

`fast_lane_due` returns false when `web_search_of(store).on` is false (`src/devops_cli/roadmap/refine/refine.py:1536`), the same condition under which `run_alternatives_round` writes no check. Without the guard, a private repository with any open P0 or P1 item would run the row and log the off reason at every tick (288 times a day). The visibility read happens only when `items` holds a P0 or P1 item that the check can take, and before any read of label events. Thus a round with no such item adds only the read of the open items, and a repository with the check off reads no label events.

### The request plan names the new reads

`_render_roadmap_run_dry_run` (`src/devops_cli/commands/roadmap_jobs.py:1027`) lists only the issue events and the newest issue. The present requirement "gh-issues-milestones-labels-runs-request-plans" of `openspec/specs/command-dry-run-class/spec.md` demands the planned requests of `devops roadmap run`, so this change needs no delta there. The plan gets 3 reads before the 2 present ones, in the order of the round: the open issues, the visibility of the repository, and the label events of each item. `StoreRequests` holds the builders (`src/devops_cli/roadmap/request_plan.py:201`, `:217`, `:670`), and `plan_conditions` holds the text of the condition "check on" (`src/devops_cli/lang/en/messages.py:5104`). One new condition text says that a P0 or P1 item that the check can take is open. The dry run of `devops roadmap sweep` prints only the names of the repositories (`roadmap_jobs.py:1551`), so it does not change.

### The dead wake code goes

| Symbol | Where | Decision |
| --- | --- | --- |
| `JobOutcome.placed_urgent`, `JobOutcome.checked_urgent` | `run.py:228`, `:229` | removed: the row `intake` places nothing and the row `alternatives` writes no check |
| `JobRow.cross_job_predicate`, `_refine_cross_job` | `run.py:262`, `:663`, `:1302`, `:1527`, `:1528`, `:1881`, `:2074` | removed: its only user is `_refine_cross_job`, false in every round |
| `after_row`, `_ignore_row`, `_waking_after` | `run.py:2026`, `:2046`, `:2148`, `:2191`, `:2270`, `:2279` | removed: no caller passes `after_row`, and `_waking_after` has no caller |
| `LaneWaker`, the `waker` argument | `src/devops_cli/server/service.py:433`, `:1032`, `:1081` | removed: no lane exists, so nothing calls `wake` |
| `IntakeStepReport.placed_urgent` and its JSON field | `src/devops_cli/roadmap/steps/intake.py:55`, `:66`, `:193`, `:199` | removed: no reader, and the field is in no document |
| `IntakeApplied.placed_urgent` | `src/devops_cli/roadmap/intake/intake.py:571`, `:576`, `:2109`, `:2232`, `:2402` | removed: its only reader is the deleted report field |

`CONST_ROADMAP_URGENT_PLACED_KEY` and `CONST_ROADMAP_URGENT_CHECKED_KEY` stay: they still name the two keys, and after this change each has a sender (`_urgent_batch`) and readers (`_batch_matches`, the fast-lane read at `run.py:931`).

### Documents and comments describe the wake that exists

The search for the texts was `git grep -niE "no code sends|cross-job|placed a P0|refinement at once|urgent_placed|urgent_checked|fast lane"` and `git grep -niE "at once|wake"` on the source, the documents, the manifests, the tests and the specs. These texts change:

| Text | What it says now |
| --- | --- |
| `src/devops_cli/config/constants.py:4554`, `:4562`, the comments of the two keys | intake places the item and gives the key, and no code sends the keys |
| `constants.py:4703`, the comment of `CONST_ROADMAP_URGENT_PRIORITIES` | a new urgent item gets its check at once |
| `src/devops_cli/config/defaults.py:958`, `:1122`, the comments of two intervals | refine and stage have a cross-job trigger |
| `src/devops_cli/lang/en/help.py:2072`, the help of `devops roadmap run` | a round where intake placed a P0 or a P1 item makes refine due |
| `docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md`, `docs/commands/roadmap.md` and the MCP tool listing snapshot | the same help, generated |
| `CONTEXT.md:79`, the term "Critical fix" | intake hands the item to refinement at once |
| `run.py:29`, `:43`, the module docstring | no code sends the keys |
| `docs/CLUSTER.md` items 14 and 17, `docs/roadmap/alternatives.md:205`, `docs/roadmap/jobs.md:10`, `:11` | no code sends the keys, or the interval alone makes the row due |

These texts stay, because they are true after the change: the comment of the `alternatives` section in `k8s/devops/configmap.yaml` and `configmap-sandbox.yaml` ("waits 20 minutes at most"), and the case `context-critical-fix` of `src/devops_cli/ai/personas/chat_eval_corpus.json`, whose expected facts are "P0" and "refinement". So the new sentence of `CONTEXT.md` keeps the word "refinement". Archived changes stay as history.

## Rejected alternatives

- **Have the `roadmap-intake` pod write a signal key in Valkey and the sweep read it.** Rejected: that is a due mark written by a job, which the record of the project forbids (`docs/adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md`), and the pod cannot create a sweep either (ADR 0049: only the router and the sweep create units). The store already holds the same fact as the Priority label of the placed item, and `_fast_lane` reads it.
- **Have the row `intake` read the result of the unit.** Rejected: the unit ends after the round that submitted it, and the intake template's `counts` output reads `/tmp/counts.json` (`k8s/devops/workflowtemplate-roadmap-intake.yaml:201`), a file that `run_intake_step` never writes (`git grep -n "counts.json" -- src/devops_cli/roadmap/steps/` prints nothing).
- **Restore a Service lane with `LaneWaker` to enqueue the two keys when a pod reports.** Rejected: the Service runs no lane (`git grep -n "def service_lanes" -- src/` prints nothing), and it would add a third writer of the state that the store already holds, with a second path that can lose a key.
- **Wake `refine` from the label webhook of the bot.** Rejected: the consumer creates nothing for a delivery of the App's own bot (`openspec/specs/roadmap-scoped-updates/spec.md`, requirement "An issues delivery creates the intake unit, and another event creates a sweep"), and the check writes no label.
- **Compare the write time of the check with the last success of the row `refine` alone, with no read time of the item.** Rejected: a round that is suspended by the failure ledger writes no success, so the key would stay on at each tick of the suspension. The read time on the item names exactly "refine has not read this check"; the last success is the guard against a second round, and the predicate reads both. The row `alternatives` differs: its eligibility time comes from the item itself, and a round that succeeded at or after that time took the item or submitted its check unit.
- **Read the running `roadmap-alternatives` Workflows in the round to exclude an item with an in-flight unit.** Rejected: that makes the due decision depend on the cluster API and adds a cluster failure path to each round that holds an urgent item. The last success of the row already shows that a round ran after the item became eligible, and `schedule.json` is an input that `run_due_jobs` reads (`run.py:2209`).

## Risks / Trade-offs

- [The alternatives row runs at the settle tick while a settled unchecked P0 or P1 item exists.] → The round submits the check unit and records its success. While that unit runs, the item has no check, but the row's last success is at or after the item's eligibility time, so the key stays off and the row does not run again. When the unit ends without a check or a failure mark, the row takes the item again at its interval and the round replaces the ended unit. A failed check puts the item into the retry delay, which the fast lane excludes (`_in_retry_delay`, `alternatives.py:914`), and the end of that delay fires the key again. The cost at each tick is one visibility read while a P0 or P1 item that the check can take exists, and one read of label events for each such item while the check is on.
- [A refine round that takes no item spends the wake of the check.] → The round records its success, so the key stays off while the item holds no read time. The next run of the row at its interval reads the check, so the check waits for that interval and wakes no further tick.
- [A normal round takes the item before its Priority settled.] → Only the fast lane has the settle rule (`_fast_lane`, `alternatives.py:967`). When the interval of the row ends in the settle time, a normal round submits the check unit, and its last success is before the eligibility time. If the item still has no check at the settle tick, that tick gives the key one time. The unit that runs stays, because the cluster answers 409 (`src/devops_cli/roadmap/alternatives_submit.py:128`), and the interval of the row starts again, as in the next risk. After that round the unit wakes the row no more. This change accepts the extra round.
- [A fast round takes the place of a normal round and restarts the interval of the row.] → `_run_alternatives_adapter` runs the fast lane when the batch holds the key, also when the row is due by its interval or by its first run. `_record_success` then writes the last success (`run.py:2121`), and the interval starts again. The items that the fast lane leaves (P2, P3 and the rechecks) then wait one interval more: 239 minutes by default, and 20 minutes in the cluster while an item has no check that the check can take. Urgent items that become eligible less than one interval apart hold the other items until a round has no key. This change accepts the wait and does not change the selection: P0 and P1 items come first in a normal round too.
- [A read of the label events fails.] → The round fails, as it does when the read of the changes fails. A failed read of the visibility gives no key at that tick, because `web_search_of` then says that the check is off. In a sweep, only the row `alternatives` fails, because `run_sweep_for_repo` goes on with the next row (`src/devops_cli/roadmap/sweep.py:335`). The next sweep reads again.
- [A round now reads the open items even when no row is due.] → The sweep already lists the open items for its orphan check (`commands/roadmap_jobs.py:1631`) and keeps one listing per sweep. The command line pays one read of the `state=open` listing per run: `_urgent_batch` reads it one time for both predicates. One existing test asserts that an idle round makes no store call, and task 1.3 gives its new expected calls.
- [Existing tests whose store holds a settled unchecked urgent item, or an urgent check with no read time, can run one more row.] → A prototype of tasks 1.2 to 1.5 passed the 33 test files that call `run_due_jobs`, `poll_round` or the sweep (607 tests). Only the test that task 1.3 names had to change.

## Open Questions

None.
