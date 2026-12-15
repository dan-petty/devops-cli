# Design: Remove Dead Project Brain Paths (#9689)

## Context

Design decisions 9, 11, and 14 of #9643 remove obsolete brain upkeep code ahead of #9691 and #9640 so live behaviors are clear and easy to extend.

## Decisions

1. **Audit trail without `brain-events` stream**: Delete the four `XADD` sites and `CONST_ROADMAP_BRAIN_EVENTS_MAX_ENTRIES`. Existing IDs-only JSON logs to Loki remain the audit trail; old `brain-events` keys expire via their 45-day TTL.
2. **Content-store-only review publish**: `publish_review` keeps `get_repo_private` and content store uploads, dropping only tracker lookup, tracker/outage comments, `tracker_issue`, and `review_no_tracker_issue`.
3. **Remove undurable gauge, alert, and panel**: Delete `BRAIN_UNDURABLE_ENTRIES`, alert `BrainUndurable`, promtool test, runbook row, and dashboard panel id 3.
4. **Remove two test-only decision points**: Delete `brain.merge_same_need` and `brain.entry_quality` (`brain_merge.py`, `brain_quality.py`, cuts files, registry/table entries, parameters, and defaults). Retain `brain.reference_relevance`.
5. **Spec ownership**: This change REMOVES three requirements (`project-brain/upkeep` tracker skip, `roadmap-project-review-page` tracker link, `metric-instruments` undurable zero start) and MODIFIES two (`project-brain/upkeep` transactions/audit/instruments and `project-brain/index` one transaction per item). Remaining requirements belong to #9691 and #9640.
