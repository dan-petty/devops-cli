# Proposal: #8236

## Why
GitHub does not move the `updated_at` timestamp of a parent issue when a sub-issue closes or reopens. The incremental read of the listing snapshot (`merged()` in `src/devops_cli/roadmap/stores/listing_snapshot.py`) currently updates only `sub_issues` when a sub-issue joins or leaves a parent, leaving `sub_issues_completed` stale for up to 24 hours until the next full read.

## What Changes
- Update `merged()` in `src/devops_cli/roadmap/stores/listing_snapshot.py` to compute per-parent `(delta_total, delta_completed)` adjustments from each changed issue whose parent or closed state changed relative to its held record, skipping parents already present in `changed`, and clamping `sub_issues >= 0` and `0 <= sub_issues_completed <= sub_issues`.
- Add unit tests in `tests/roadmap/stores/test_listing_snapshot.py` covering a sub-issue that closes, reopens, joins closed, leaves closed, and verifying `IncrementalListing.read` performs one read request and zero per-issue requests.

## Capabilities
### Modified Capabilities
- `roadmap-intake-listing`: Update `merged()` to keep parent `sub_issues_completed` current alongside `sub_issues` during incremental snapshot merges.

## Impact
- `src/devops_cli/roadmap/stores/listing_snapshot.py`
- `tests/roadmap/stores/test_listing_snapshot.py`

## Feasibility
Confirmed in `src/devops_cli/roadmap/stores/listing_snapshot.py` (`merged()` at line 408) and `src/devops_cli/roadmap/stores/store.py` (`GitHubState`, `IssueRecord.sub_issues_completed`); #8211 is already closed and merged.

## Existing Tool Considered
Alternates check of 2026-12-03 recorded `none`: `gidgethub` (ADR 0006) handles HTTP requests without holding an issue listing snapshot or derived sub-issue counts. Updating `merged()` in `listing_snapshot.py` reuses the held sub-issue records with zero extra GitHub requests (estimated cost: ~3,000 tokens / 30 min).
