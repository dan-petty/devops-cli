# Proposal: #11068

## Why
The `fix_conflict` job writes the agent result as a patch (`write_patch`) and applies it to a depth-1 clone at a SHA recorded by `prepare` (`publish_patch`). A moved branch rejects the SHA-pinned lease, and a moved default branch pushes onto a stale base (part 4 of `#10719`).

## What Changes
- Add `HeadMovedError` and `publish_branch` in `src/devops_cli/roadmap/phases/publish.py`: fetches `target.branch` from the agent clone as pure git objects into an isolated repository, performs one bounded `git fetch origin` and `git rebase origin/<default>`, runs existing tree safety refusals and `before_push`, and pushes with `--force-with-lease` (no recorded SHA pin).
- Update `src/devops_cli/roadmap/steps/fix_conflict_phases.py` to remove `write_patch` and call `publish_branch` instead of `publish_patch`, mapping `HeadMovedError` to `FailureClass.HEAD_MOVED`.
- Add unit tests in `tests/roadmap/phases/test_roadmap_phase_publish_branch.py`.

## Capabilities
- `fix-conflict-branch-clone`: `fix_conflict` works and publishes on a real branch clone with bounded fetch, rebase, and unpinned `--force-with-lease`.

## Impact
Only `fix_conflict` switches to `publish_branch`; `publish_patch` remains unchanged for `implement`, `stage`, and `fix_checks` (`#11063`, `#11064`, `#11065`).

## Feasibility
`publish` already mounts `/run/roadmap` read-only (`k8s/devops/runner-sizes/base/cronjob-runner.yaml:303-305`), and `clone_branch` already creates a real tracking branch.

## Existing Tool Considered
Plain `git` (already in use). No new git wrapper dependency is added. Estimated cost: about 10,000 tokens and 1 hour.
