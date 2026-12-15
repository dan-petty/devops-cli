# Remove Dead Project Brain Paths and Two Unused Decision Points (#9689)

## Why

The owner decided that agents build, use, improve, and keep a hosted shared project brain in `valkey-roadmap` (#9643). Before #9691 and #9640 change brain upkeep, dead paths must be removed: the brain tracker issue and its comment publisher, the zero-valued `devops_cli_brain_undurable_entries` gauge and its alert/panel, unused no-op upkeep helpers and cap defaults, the unread `brain-events` Redis stream writes, and the two test-only decision points (`brain.merge_same_need` and `brain.entry_quality`).

## What Changes

- Remove `CONST_ROADMAP_BRAIN_TRACKER_MARKER`, `is_brain_tracker_issue` and its callers, `_ensure_tracker_issue`, `tracker_store`, `tracker_comment_insights`, `undurable_entries`, `tracker_created`, and `BRAIN_UNDURABLE_ENTRIES` with its primer.
- Remove tracker-comment posting from `src/devops_cli/roadmap/project_review/publish.py`, drop `tracker_issue` and `review_no_tracker_issue`, and update publish help text to name the content store only.
- Remove `_correct_stale_blocks`, `_merge_tools_by_canonical_id`, the `signals` task stub / `signals_fn`, and unused cap defaults.
- Remove all four `XADD` writes to `brain-events`, `_EVENTS_KIND`/`_KIND_EVENTS`, and `CONST_ROADMAP_BRAIN_EVENTS_MAX_ENTRIES`; keep IDs-only Loki audit lines.
- Remove `brain_merge.py`, `brain_quality.py`, their cuts files, registry/table rows, timeout constants, JEV limits, and ask parameters; keep `brain.reference_relevance`.
- Remove alert `BrainUndurable` (and promtool case), dashboard panel id 3 and variable reference, and update docs and skill copies.

## Capabilities

### Modified Capabilities
- `project-brain/upkeep`
- `project-brain/index`
- `roadmap-project-review-page`
- `metric-instruments`

## Impact

- Code: `src/devops_cli/roadmap/`, `src/devops_cli/commands/`, `src/devops_cli/config/`, `src/devops_cli/lang/en/`, `src/devops_cli/telemetry/instruments.py`.
- Manifests & Docs: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/devops/dashboards/project-brain.json`, `k8s/README.md`, `docs/roadmap/`, `docs/TELEMETRY.md`, `docs/commands/roadmap.md`, skill files.
