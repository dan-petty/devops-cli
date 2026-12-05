# Proposal: #8221

## Why
`_sync_onboarding_issue` in `src/devops_cli/github/onboard/service_onboard.py` has three defects:
1. It compares the rendered report directly against the issue body text without closing an open fenced code block via `closed_body`, causing repeated `PATCH` writes whenever `with_record` closes an open fence.
2. It reuses the stale record read by `_find_open_onboarding_issue` for its `PATCH`, losing record marks written by other lanes between listing and write instead of writing through `GitHubRoadmapStore.write_issue_body`.
3. It slices up to the first job block (`_own_text_and_job_blocks`) and replaces everything before it, discarding any text a person wrote below the report and above the first job block.

## What Changes
- Define `CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER` in `src/devops_cli/config/constants.py` and append it after closing open fences with `closed_body` in `_render_onboarding_issue`.
- Normalize open fences with `closed_body` and split at `CONST_ROADMAP_ONBOARD_ISSUE_END_MARKER` (falling back to `_own_text_and_job_blocks` when absent for legacy open issues, migrating on write) inside `_sync_onboarding_issue`.
- Write updated issue bodies through `GitHubRoadmapStore.write_issue_body` (backed by a session runner over `GitHubSession`) so the live issue and its record block are re-read inside `_JOB_RECORD_LOCK` before patching.
- Add tests covering open fences, concurrent record marks, person text below the report, and migration of open issues without the end marker in `tests/github/onboard/test_service_onboard.py`.

## Capabilities
- `repos-onboard`: Preserve concurrent record marks and person text on onboarding issues, close open fences before comparing, and migrate open issues to the end marker.

## Impact
- `src/devops_cli/config/constants.py`
- `src/devops_cli/github/onboard/service_onboard.py`
- `tests/support/github_repository.py`
- `tests/github/onboard/test_service_onboard.py`

## Feasibility
Confirmed in `src/devops_cli/github/onboard/service_onboard.py` (`_render_onboarding_issue`, `_own_text_and_job_blocks`, `_sync_onboarding_issue`) and `src/devops_cli/roadmap/stores/github_store.py` (`GitHubRoadmapStore.write_issue_body`).

## Existing Tool Considered
Reuses the repository's existing `closed_body` (`roadmap/stores/store.py`) and `GitHubRoadmapStore.write_issue_body` (`roadmap/stores/github_store.py`). No external tool merges onboarding reports with roadmap records and person text.
