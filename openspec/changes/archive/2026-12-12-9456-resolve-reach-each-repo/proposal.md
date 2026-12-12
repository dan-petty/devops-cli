# Proposal: #9456

## Why
The scheduled resolve runs read only the first repository of `service.repos`. The limit of 5 items stops the loop after the first repository, and in mode `plan` the same 5 items stay eligible, because a plan run writes no mark. On 2026-12-11, 5 runs in a row took the same first repository, and 3 of the same items went to the model again in each run. The other 8 repositories had 50 eligible items that no run read. The specs say that each run covers each repository.

## What Changes
- A run reads the repositories from a start that moves one place for each period of the schedule (4 hours), so each repository is first in turn.
- Each repository takes its share of what remains of the limit (the remainder divided by the repositories left, rounded up), so one repository cannot take the whole limit.
- The specs say how a run divides the limit, and say that a plan run sends an item again to the model.

## Capabilities
Modified: `roadmap-resolve`, `roadmap-resolve-schedule`.

## Impact
No new setting. The limit and the spend cap of the run stay the same, so the spend does not change. A run reads more repositories and fewer items of the first one.

## Feasibility
`git grep -n "remaining" src/devops_cli/commands/roadmap_jobs.py` shows the loop that gives all of `remaining` to the first repository. The test with 2 repositories, 5 items in each and a limit of 5 fails before the change (the second repository is not read) and passes after it.

## Existing Tool Considered
No open tool divides a per-run item limit over several repositories (the alternatives check of the issue found none). The change is 2 small pure functions and one loop edit, about 25 lines. The clock gives the start of the row, so no cursor is stored.
