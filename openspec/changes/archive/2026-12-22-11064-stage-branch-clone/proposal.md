# Proposal: #11064

## Why
The `stage` job published plan commits with `publish_patch` to a depth-1 clone at a recorded SHA (part 2 of `#10719`).

## What Changes
- `src/devops_cli/roadmap/stage/stage_phases.py`: `push_plan` now commits plan files directly on the real branch clone and pushes via `publish_branch` (no `write_patch` or `publish_patch`).
- `src/devops_cli/roadmap/stage/stage_job_phases.py`: record `default` branch in `StageState`, commit the validated plan onto a branch clone in `_Publish.push`, push via `publish_branch` (bounded fetch + rebase onto `origin/<default>` + unpinned `--force-with-lease`), and diff against `refs/remotes/origin/<default>` in `_Publish.check`. Note: `_Publish.stage` keeps the bounded `plan.patch` read/validation (`false_premise` and patch size limit checks tested by existing stage tests).

## Capabilities
- `stage-branch-clone`: `stage` publishes through `publish_branch` with bounded fetch, rebase, and unpinned `--force-with-lease`.

## Impact
No `publish_patch` call remains anywhere in `src/devops_cli/roadmap/stage/`.

## Feasibility
Reuses the merged `publish_branch` helper from PR `#11071` (`#11068`).

## Existing Tool Considered
Plain `git` (already in use). No new dependency. Estimated cost: about 8,000 tokens and 45 minutes.
