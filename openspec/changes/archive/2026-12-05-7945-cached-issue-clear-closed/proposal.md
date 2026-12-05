# Proposal: Read issue fresh in closed-issue label clear (#7945)

## Why

`clear_closed_labels` (`src/devops_cli/roadmap/status_sync.py`) reads each closed issue with `store.issue(number)` before removing its `status/*` and `owner/*` labels. Without `fresh=True`, `BrainIssuesStore.issue` serves a cached entry younger than `DEFAULT_BRAIN_ISSUE_MAX_AGE_SECONDS` (3600 s). When an issue closes without a webhook delivery refreshing the cache, the stale entry still reports `OPEN`, delaying label removal for up to an hour.

## What Changes

- Update `clear_closed_labels` in `src/devops_cli/roadmap/status_sync.py` to call `store.issue(number, fresh=True)`.
- Keep accepted ADR `docs/adr/0042-issues-labels-and-body-records-hold-roadmap-state.md` body unchanged (its `Status History` already records that the Service removes `status/*` and `owner/*` of a closed issue).
- Add regression tests in `tests/roadmap/test_roadmap_status_sync.py` verifying that `clear_closed_issues` reads with `fresh=True` when cached state disagrees with live GitHub state.
- Update `openspec/specs/roadmap-item-labels/spec.md` to specify the fresh-read requirement.

## Capabilities

### Modified Capabilities
- `roadmap-item-labels`: `clear_closed_labels` reads the issue with `fresh=True` before removing `status/*` and `owner/*` labels.

## Impact

- Affected code: `src/devops_cli/roadmap/status_sync.py`.
- Affected tests: `tests/roadmap/test_roadmap_status_sync.py`.
- Affected specs: `openspec/specs/roadmap-item-labels/spec.md`.
