# Proposal: #11063

## Why
The `implement` job writes the agent result as a patch (`write_patch`) and applies it with `publish_patch` to a depth-1 clone at a SHA recorded by `prepare` (part 1 of `#10719`).

## What Changes
- Remove `write_patch` from `agent_implement` in `src/devops_cli/roadmap/implement/implement_phases.py`.
- Replace `read_output(patch)` + `publish_patch` with `publish_branch(target, clone_path, default_branch=state.default, before_push=before_push)` in `_push`.

## Capabilities
- `implement-branch-clone`: `implement` works and publishes on a real branch clone using `publish_branch`.

## Impact
No patch handoff between `agent` and `publish` in `implement`; `publish_branch` keeps `#3700` hook/config isolation, tree safety refusals, bounded fetch+rebase, and unpinned `--force-with-lease`.

## Feasibility
Reuses the merged `publish_branch` helper and `HeadMovedError` from PR `#11071` (`#11068`).

## Existing Tool Considered
Plain `git` (already in use). No new dependency. Estimated cost: about 6,000 tokens and 30 minutes.
