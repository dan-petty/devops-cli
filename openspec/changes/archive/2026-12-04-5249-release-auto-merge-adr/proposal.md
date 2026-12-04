# Proposal: #5249

## Why
`.github/workflows/release-merge.yml` currently merges the release pull request only when `devops_cli.release.merge_candidate` confirms all checks and `mergeable_state` pass. When a required check is still running or GitHub reports a temporary state, the 6-hour job fails to pick the pull request. Under owner decision 1 (2026-11-12), `release-merge.yml` checks static guards only and arms GitHub auto-merge with `--match-head-commit`, while immutable releases draft first and publish after container images succeed. ADR 0013 contradicts the live workflow (`publish.yml`, draft releases, agent rule wording) and has no Considered Options section, so a new record (ADR 0050) supersedes it.

## What Changes
- Update `.github/workflows/release-merge.yml` to drop `checks: read` permission and arm auto-merge with `gh pr merge "$NUMBER" --repo "$REPOSITORY" --auto --squash --match-head-commit "$HEAD_SHA"`.
- Remove check-run and mergeability guards (`_check_refusals`, `MERGEABLE_STATES`, `read_check_runs`, `read_required_check_names`, and unused check/mergeable messages) from `src/devops_cli/release/merge_candidate.py` and its tests.
- Add a workflow contract test in `tests/invariants/test_workflow_contracts.py` asserting that required checks `Static Analysis`, `Tests & Coverage`, and `Semantic PR title` never skip on `pull_request`.
- Add `docs/adr/0050-release-please-drafts-and-auto-merges-releases.md` superseding ADR 0013, recording owner decision 1, immutable publish order, `release-please-config.json` and squash settings, revisit condition (`release-please` 17.6.0), and restated rules under `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`.
- Update ADR 0013 status and move code, workflow, and documentation citations (`publish.yml`, `src/devops_cli/roadmap/resolve.py`, `RELEASE_CYCLE.md`) to ADR 0050.

## Capabilities
- `release-scheduled-merge`: Narrow `merge_candidate` to static guards, remove `checks: read`, arm `gh pr merge --auto`, and enforce required pull request jobs never skip.

## Impact
- `release-merge.yml` arms GitHub auto-merge after static guards instead of failing when required checks are still running.
- Required checks (`Static Analysis`, `Tests & Coverage`, `Semantic PR title`) remain protected by workflow contract tests and `Tests on Main` (`release_files`).
- ADR 0050 becomes the active release decision record within `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`.

## Feasibility
Confirmed in `.github/workflows/release-merge.yml`, `src/devops_cli/release/merge_candidate.py`, `.github/workflows/ci.yml`, `.github/workflows/pr-checks.yml`, `release-please-config.json`, `docs/adr/0013*`, and `tests/invariants/test_adr_superseded_citations.py`.

## Existing Tool Considered
GitHub auto-merge (`gh pr merge --auto`, `https://github.com/cli/cli`, MIT, maintained) and `release-please` 17.6.0 (`draft`, `force-tag-creation`) already cover auto-merge gating and draft releases. Only local static guards (`release_files`, `merge_candidate`) and ADR records remain.
