# Proposal: #5026

## Why

The orphan rule, the rejected plans and the drafts of closed items run only inside the read of a
stage round (#5026). The cleanup uses no model, but it waits for the `stage` row, which is due every
37 minutes. The same read holds the stage selection, so a cleanup change also moves planning code.

## What Changes

- A new step `devops roadmap step cleanup` (`steps/cleanup.py`) with one JSON result line and the
  exit codes 0, 1 and 75. It deletes an orphan branch after 3600 s when no pull request and no stage
  Job holds the item, deletes the App-only branches of closed items and the empty App-only branches
  of items that are not Ready, and judges a closed plan pull request one time.
- A new `cleanup` row in the status lane, due every 11 minutes and on a first run. Each delete leases
  the judged commit (`git push --force-with-lease`), so the removal of a staged branch no longer
  deletes a branch whose tip moved.
- The `stage` row of the Service plans only: `read_stage_round(cleanup=False)`. A stage Job keeps the
  cleanup of its own item. The `freed` read (#4559) goes: a recovered orphan waits for the cleanup
  row.
- The gauge `devops_cli_roadmap_issue_branches`, the alert `RoadmapIssueTwoBranches` and its promtool
  test.
- A command, a row, a metric and an alert are observable, so the change carries spec deltas.

## Capabilities

- New: `roadmap-stage/cleanup`.
- Modified: `roadmap-stage/job` (the stage row cleans nothing, an evicted Job leaves its orphan to
  the cleanup row), `roadmap-service-alerts` (a new alert).

## Impact

Candidate branches `<branch>-<i>` of #5533 are out of scope: #5533 adds their two rules to the
cleanup step. The live proof of 24 h runs after the release (#5996). The `cleanup` row reads each
open staged plan pull request once for each run: at an 11 minute interval it adds about 3.4 times the
requests of the stage row, which ran every 37 minutes.

## Feasibility

Checked on the code of origin/main: `steps/cleanup.py` did not exist, `STATUS_LANE_ROWS` held no
`cleanup` row, and `_reconcile`, `_orphans` and `_rejections` ran only in `read_stage_round`.
`grep -rn issue_branches src` found nothing. The `stage` row already runs in the status lane, so the
change does not move the row. It moves the cleanup out of it. The issue gives stage line numbers that
are 10 lines too low.

## Existing Tool Considered

`git push --force-with-lease=<ref>:<sha>` covers the delete of one branch against a judged commit,
and the step uses it. No open tool covers the roadmap rules (`stage.pending` age, pull request check,
live unit check, App-only rules), so the step reuses the existing read functions of the stage module
and adds only the App-only scan and the result line. Cost: about 0.5M tokens and 0.5 agent-day.

This change fits one pull request.
