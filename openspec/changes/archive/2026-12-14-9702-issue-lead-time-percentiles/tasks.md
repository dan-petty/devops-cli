# Tasks: #9702

## Implementation

- [x] 1.1 Add `listing.issue_lead_time_p50` and `listing.issue_lead_time_p85` to `src/devops_cli/roadmap/project_review/catalog.yaml`.
- [x] 1.2 Keep optional `created_at` and `closed_at` on `Item` and copy them in `item_of` (`src/devops_cli/roadmap/stores/store.py`).
- [x] 1.3 Add `nearest_rank_percentile`, compute 7-day p85 and per-phase `aging_count` in `get_item_age_metrics`, declare `ROADMAP_AGING_ITEMS`, and emit it in `_emit_item_phases`.
- [x] 1.4 Regenerate `docs/TELEMETRY.md` and add `Issue lead time` to `CONTEXT.md`.

## Verification

- [x] 2.1 Add tests in `tests/roadmap/project_review/test_review_catalog.py` and `tests/github/test_github_metrics.py`, verify request budget and signal links, and pass strict validation.
