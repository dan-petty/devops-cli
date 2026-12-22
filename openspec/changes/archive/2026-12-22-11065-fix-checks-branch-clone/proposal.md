# Proposal: #11065

## Why
The `fix_checks` job writes the agent result as a patch (`write_patch`) and applies it with `publish_patch` to a depth-1 clone at a SHA recorded by `prepare` (part 3 of `#10719`).

## What Changes
- Update `Publisher` in `src/devops_cli/roadmap/steps/fix_checks.py` to accept `(target, clone_path, default_branch, message, before_push)`.
- Update `src/devops_cli/roadmap/steps/fix_checks_phases.py` to remove `write_patch` and `read_output(patch)`, pass the agent clone path to `repair.publish`, call the shared `publish_branch` helper in `job_repair`, and map `HeadMovedError` to `FailureClass.HEAD_MOVED`.
- Update `Repair` fakes in `tests/github/test_github_app_identity.py` and `tests/roadmap/steps/test_roadmap_step_fix_checks.py`.

## Capabilities
- `fix-checks-branch-clone`: `fix_checks` works and publishes on a real branch clone using `publish_branch`.

## Impact
No patch handoff between `agent` and `publish` in `fix_checks`; `publish_branch` keeps full `#3700` hook/config isolation and tree safety refusals.

## Feasibility
Reuses the merged `publish_branch` helper and `HeadMovedError` from PR `#11071` (`#11068`).

## Existing Tool Considered
Plain `git` (already in use). No new dependency. Estimated cost: about 8,000 tokens and 45 minutes.
