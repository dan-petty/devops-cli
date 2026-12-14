# Proposal: #9817

## Why

#9817: owner goals of 2026-12-13 say that a new P0 or P1 issue reaches `status/ready` in minutes, and that every P0 issue is at the top of the list in every round. In the 219 P0 and P1 issues created since 2026-11-29, intake set the priority label in 0.1 minutes (p50). The first alternatives check came 212 minutes (p50) and 570 minutes (p90) after creation, and `status/ready` came 475 and 1715 minutes after creation. None of the 94 items that reached Ready did so within 60 minutes, and 0 of 94 reached Ready before the check.

The wait is in the alternatives row. It runs every 239 minutes, sorts unchecked items by issue number, and fills the round with due rechecks, which are 61% of its cost. The P0 wake of #1515 does nothing in the Service: `lanes_to_wake` reaches the refine lane, but the key `opened` is not in `CONST_ROADMAP_REFINE_BATCH_KEYS`, so no row is due. `placed_critical_or_p0` ignores P1. Refine takes the New items of open milestones before the P0 items of the backlog.

## What Changes

- `select_items` takes the unchecked items by priority and then by number, and takes only unchecked items while one exists: no recheck in that round.
- `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`: `roadmap.alternatives.first_pass_limit` is 3, `backlog_interval_minutes` is 20 and `backlog_threshold` is 1. The row runs every 20 minutes while an item has no check.
- `IntakeApplied.placed_urgent` and `JobOutcome.placed_urgent` (renamed from `placed_critical_or_p0`) count P1 items as well. A round where intake and refine run together makes refine due after a P1 placement too.
- `Coverage.takeable` counts the unchecked items that a round can take, which leaves out an item in the retry delay. `AlternativesPlan.queue` returns it in place of `Coverage.unchecked`, so an item whose check failed lately does not hold the 20 minute cadence. A round with only such items rechecks, and a recheck is no backlog round. The gauge of unchecked items still counts them.
- The batch keys of the alternatives row and of refine gain the internal keys `internal/roadmap/urgent_placed` and `internal/roadmap/urgent_checked`. They are no GitHub action, so a plain `opened` never makes a model row due. The scoped update of an urgent placement no longer wakes lanes with the delivery key.
- `ServiceManager.enqueue_trigger_after` enqueues the key of a placement on the alternatives lane after 10 minutes (`CONST_ROADMAP_ALTERNATIVES_SETTLE_SECONDS`). A round with that key is the fast lane: at most 4 unchecked P0 and P1 items whose last Priority label event is at least 10 minutes old (`select_items(fast=True)`).
- `LaneWaker` lets a round wake another lane. When the alternatives row writes the check of a P0 or a P1 item, it enqueues the key `urgent_checked` on the refine lane, so refine does not wait for its interval. The write of the bot sends no webhook.
- `_select_round` of refine takes every P0 item first, in a milestone or not.
- Documents: `docs/CLUSTER.md`, `docs/roadmap/alternatives.md`, `docs/roadmap/jobs.md`, `docs/roadmap/refine.md`, the docstring of `src/devops_cli/roadmap/run.py` and the help text of `devops roadmap run`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-alternatives/selection`: the order and the cap of a round, the cadence of the Service row, and the fast lane.
- `roadmap-scoped-updates`: an urgent placement wakes the alternatives lane with an internal key, and the check of an urgent item wakes the refine lane.
- `roadmap-refine/selection`: a new requirement for the order of a round.
- `roadmap-intake-failures`: the requirement about the `refine_due` stamp is removed. The stamp is gone since #4565.

## Impact

- Cost: 104 items in 7 days and 0.0034 USD for each item give about 0.73 USD a day for new items with a round of 3 items every 20 minutes at most. A round with no item to check reads the listing only. Rechecks run only in a round with no unchecked item.
- GitHub requests: a fast round reads the label events of each unchecked P0 or P1 item that it considers, one request each, at most one round for each placement.
- A placement wakes the Service one time, with one timer. A restart cancels the timers, and the row finds the item at its next round, within 20 minutes.
- A person who sets a P1 label by hand, and an intake round of the poll, send no wake. The 20 minute cadence takes those items.

## Feasibility

Read on origin/main on 2026-12-14:

- `src/devops_cli/roadmap/alternatives.py` `select_items` sorted `unchecked` by number and added the due rechecks. `first_pass_limit` capped the sum.
- `RowCadenceConfig.backlog_interval_minutes` and `backlog_threshold` exist for the alternatives row (`AlternativesConfig` inherits them), and the queue of the row was the count of unchecked items, also one in the retry delay (`AlternativesPlan.queue` returned `Coverage.unchecked`).
- `CONST_ROADMAP_REFINE_BATCH_KEYS` holds `edited`, `labeled` and `unlabeled`. The wake of `run_scoped_update` after a P0 placement enqueued `("webhook", "issues", "opened")` on the refine lane, which no row declares.
- `_own_write_refusal` in `webhooks.py` refuses each delivery of the bot, so the check that the alternatives row writes wakes nothing.
- The due marks `refine_due` and `stage_due` are gone (#4565, ADR 0049).
- The fake of the store records label events, and `store.label_changes` is one request for each item on GitHub.

## Existing Tool Considered

Argo Events and a Kubernetes controller could carry a delayed wake, but the Service already owns the lane queues and the wake of `lanes_to_wake`. A `threading.Timer` of the standard library and a small hook cost about 120 lines and no dependency, and an Argo Events sensor would add a component, a secret and a second path that decides what is due (ADR 0049 rejects this).
