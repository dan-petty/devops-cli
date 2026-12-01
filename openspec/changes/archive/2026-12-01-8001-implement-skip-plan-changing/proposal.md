# Proposal: implement starts while the plan is still changing

## Why

#8001: the row `implement` creates a runner Job for an item that the Job then leaves out. The Service
records that Job as a stop of class `ci_infra`, counts a failed attempt and spends a continuation.

The Service and the Job select with the same code, `plan_implement`, at different times:

- The judge reads no check-out of a stage Job (`stage.job`), so the round takes an item whose plan a
  stage Job still revises.
- The round judges all items first and creates the Job minutes later. In that time the row `watch`
  can mark the plan ready for review.
- `publish` writes no result for a run that `prepare` ended with a left-out reason, so the report
  reads a Job that ended without a result.

## What Changes

- The selection leaves out an item that a stage Job checked out.
- The round judges each selected item again right before it creates its Job.
- The row `watch` reads an item again before it marks its plan draft ready, and leaves a draft that
  a Job holds.
- `publish` records `implement.result` as `skipped` for a left-out item. The report of such a Job
  counts no attempt, writes no stop, and sets the item back to Planned or Ready. After three in a
  row, the next one stops the item, so a lasting disagreement cannot make Jobs without end.
- The test fixture `clock` keeps the waits of `subprocess` real. `Popen.wait(timeout=)` polls with
  `time.sleep`, so under load a real `git` child moved the faked clock by hours, and the second
  GitHub request of a round found its quota expired.

## Capabilities

- `roadmap-implement-job/selection`
- `roadmap-implement-job/runner-job`
- `roadmap-implement-job/stops`
- `roadmap-implement-job/record`
- `roadmap-watch-row`

## Impact

A new record key `implement.skips` and a new value `skipped` of `implement.result`. Each Job create
costs one more read of the issue, the pull request, its checks and the branches of `origin`. Each
ready mark of a plan costs one more read of the issue. The change fits one pull request.

## Feasibility

Confirmed on 2026-12-01 (UTC), runner and Service v0.268.2 unless named:

- #7970: the stage Job ran from 01:50:19 to 02:02:03. The round created an implement Job at 01:59:41,
  and `kubectl -n devops logs` of its `prepare` shows "The check Plan Check of its plan pull request
  still runs." after the force push of 02:01:36 (timeline of pull request #7997).
- danielpetty.com#149: the timeline of #154 shows `ready_for_review` at 03:33:59. The round that
  started before 03:31:26 created the Job at 03:34:27, and the Service logged
  `result=stopped class=ci_infra tokens=0`.
- github-workflows#37: `ready_for_review` of #63 at 03:42:21, Job created at 03:42:25, from a round
  that started before 03:41:06, with the same result line.

## Existing Tool Considered

Kubernetes Jobs and a Lease give no rule that reads the facts of a pull request, and ADR 0021
rejects a Lease for each lock. The record of the item already holds both check-outs
(`implement.job`, `stage.job`), and `plan_implement` already holds the rules, so the change reuses
them. Cost: about 60,000 tokens to build, 10,000 to keep and 10,000 to fix, about half a day. The
change deletes no internal code.
