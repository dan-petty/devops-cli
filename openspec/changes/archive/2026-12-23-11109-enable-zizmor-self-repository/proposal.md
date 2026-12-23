# Proposal: #11109

## Why
`.github/zizmor.yml` disabled `self-repository` until actionlint supported GitHub's `$/<path>` syntax. The pinned actionlint now accepts `$/`, and `release.yml` already uses `$/.github/workflows/publish.yml`.

## What Changes
Re-enable `self-repository` in `.github/zizmor.yml`, change all 30 `uses: ./.github/` references across 15 workflow files to `uses: $/.github/`, and update `tests/roadmap/test_roadmap_runner_tools.py` to match `$/.github/actions/devtools-commands`.

## Capabilities
- `ci-zizmor-self-repository`: local actions resolve from the running workflow commit.

## Impact
Each local action and reusable workflow runs from the workflow's own commit (`github.sha`) rather than the checked-out working tree. For `publish.yml` and `release-image.yml`, each job's action now comes from the workflow commit instead of `inputs.sha` when re-run against an older commit.

## Feasibility
Confirmed by passing `zizmor`, `actionlint`, and `tests/roadmap/test_roadmap_runner_tools.py`.

## Existing Tool Considered
Uses existing `zizmor` and `actionlint` hooks. No new tool is needed.
