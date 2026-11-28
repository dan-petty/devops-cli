# Proposal: #4873

## Why
`devops roadmap intake --title ... --body-file ... --confirm` can open an issue and then lose track of it in two situations:
1. When `gh api -X POST repos/<owner>/<repo>/issues` times out (exit code 124), GitHub may still open the issue, yet intake reports the candidate as not written so a caller can retry and file a duplicate.
2. When the roadmap Service intake or another writer labels the newly created issue first, `set_field(Priority)` raises `RoadmapItemChangedError` or a later read/write fails while losing the created issue number, causing intake to print `"Intake placed 0 item(s)."` and omit `Filed #N.`.

## What Changes
- Reconcile a timed-out `GitHubRoadmapStore.create_issue` (exit code 124) by reading the first page of newest issues once (`newest_issues_path`) and returning the first open non-PR issue with the matching title and `source/*` label; raise the timeout error if none matches, with no second create call in the same run.
- Invoke `on_filed(number)` as soon as `create_issue` returns a filed issue number so `Filed #N.` prints before follow-up writes run, and preserve `filed` numbers even if a later write fails.
- On `RoadmapItemChangedError`, re-check the created/target issue (`store.item(number, fresh=True)`): if it already holds a `priority/*` label placed by another writer, count it as placed (`placed += 1`, updating `placed_critical_or_p0` and `filed`) rather than skipping it.
- When a step fails after `create_issue` succeeded, keep `Filed #N.` and the failed step in the report and omit the `"the next run tries them again"` retry prompt while exiting non-zero.

## Capabilities

### Modified Capabilities
- `github-session-retry` / `roadmap-store-write-failure` (tracked as `intake-create-reconciliation` new capability describing the store + intake contract).

## Impact
- Prevents duplicate issue creation on create timeouts and eliminates false `"0 item(s)"` output when event-driven Service intake races ahead of local intake.
- Reuses existing `newest_issues_path`, `_NEWEST_ISSUES_PAGE`, and `store.item(..., fresh=True)`; adds no external tools or model calls.

## Feasibility
Confirmed against `src/devops_cli/roadmap/stores/github_store.py` (`create_issue`, `newest_issues_path`), `src/devops_cli/roadmap/intake/intake.py` (`apply_intake`, `_apply_placement`, `raise_for_failed_placements`), and `src/devops_cli/commands/roadmap_jobs.py` (`intake_cmd`).

## Existing Tool Considered
No open tool reconciles GitHub issue creation timeouts without an idempotency key; implemented directly in `GitHubRoadmapStore.create_issue` and `apply_intake`.
