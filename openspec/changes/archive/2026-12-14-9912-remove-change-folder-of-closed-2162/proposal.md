# Proposal: #9912

## Why

Issue #2162 closed as not planned on 2026-12-14 and folded its 17 review and scanner test files into #6420. The active change folder `openspec/changes/2162-mutation-runs-decide-which-of-the/` stays on `main`. `devops roadmap inbox` flags an active change folder whose issue is closed as `stale_change`, and `openspec list` shows it as a change in progress.

## What Changes

Delete the active change folder `openspec/changes/2162-mutation-runs-decide-which-of-the/` with `git rm -r`. No source file, test, or specification changes.

## Capabilities

None. The change removes an unbuilt plan folder and changes no behavior.

## Impact

`openspec list` and `devops roadmap inbox` no longer list the closed #2162 plan as active work. Issue #6420 tracks the 17 test files and their security-guard test rules.

## Feasibility

- `devops gh issue view 2162 --json state,stateReason` shows `CLOSED` with reason `NOT_PLANNED`.
- `openspec/changes/2162-mutation-runs-decide-which-of-the/` contains only `proposal.md`, `design.md`, `tasks.md`, and `.openspec.yaml`, with no spec deltas.
- `openspec validate --all --strict` passes with 545 items after removing the folder.

## Existing Tool Considered

`git rm -r` removes the unbuilt change folder. `openspec archive` applies delta specifications and records delivered work, so it does not fit an issue closed as not planned (`docs/ROADMAP_WORKFLOW.md`).
