# Proposal: Time lane round steps outside rows and reuse held listing for idle checks (#9199)

## Why
The intake lane spends most of its round time outside its row without span or metric attribution, and its post-round idle check sends a fresh `state=open` listing request even though the store already holds the incremental listing.

## What Changes
- Wrap outside-row steps (`changes`, `newest_issue`, `comment_stamps`, `idle_check`) in child spans (`service.step <step>`) under `service.job` and emit `devops_cli_roadmap_step_seconds` with `row="round"` and `lane`.
- Wrap `IncrementalListing.read` in span `roadmap.listing read` (`repository`, `mode`, `issue_count`, `lock_wait_seconds`) and emit `listing` step seconds under `row="round"` outside a row and under the active row name inside a row.
- Add `changes`, `newest_issue`, `comment_stamps`, `idle_check`, and `listing` to `StepName`, add optional `lane` to `observe_step`, and update `ROADMAP_STEP_SECONDS` and `docs/TELEMETRY.md`.
- Select open issues from `_every_issue()` in `GitHubRoadmapStore.open_items()` when an incremental listing is present.
