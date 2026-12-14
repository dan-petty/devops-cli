## Tasks
- [x] Add five round step names to `StepName` and optional `lane` plus `step_scope` to `step_metrics.py`
- [x] Trace and time `IncrementalListing.read` with `roadmap.listing read` span attributes and active row scope
- [x] Trace and time `changes`, `newest_issue`, `comment_stamps`, and `idle_check` in `roadmap/run.py`
- [x] Reuse `_every_issue()` in `GitHubRoadmapStore.open_items()` when an incremental listing is present
- [x] Update `ROADMAP_STEP_SECONDS` description and regenerate `docs/TELEMETRY.md`
- [x] Add span, metric, and idle-check listing tests in `tests/roadmap/test_roadmap_service_idle.py`
