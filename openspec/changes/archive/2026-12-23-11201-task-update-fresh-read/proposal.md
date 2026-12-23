# Proposal: #11201

## Why
When a task job executes an `update_issue` action, `_run_action` in `src/devops_cli/roadmap/task_publish.py` reads the target issue via `store.issue(action.number)` without `fresh=True`. `GitHubRoadmapStore.issue` returns the cached brain copy for up to 3600 seconds, so building the updated body from it and calling `write_issue_body` can overwrite a recent edit. Checking the other `write_issue_body` callers found the same defect in `_repair_one` (`src/devops_cli/roadmap/repair.py:206`), which calls `store.item(stalled.item.number)` without `fresh=True`.

## What Changes
- Pass `fresh=True` in `src/devops_cli/roadmap/task_publish.py` (`store.issue(action.number, fresh=True)`).
- Pass `fresh=True` in `src/devops_cli/roadmap/repair.py` (`store.item(stalled.item.number, fresh=True)`).
- Leave `consolidate_apply.py` (`store.read_issue_body`, uncached) and `service_onboard.py` (live `session.rest("GET", ...)`) unchanged.
- Add regression tests in `tests/roadmap/test_roadmap_task_publish.py` and `tests/roadmap/test_roadmap_repair.py`.

## Capabilities
- Modified: `roadmap-task` — `update_issue` reads the target issue with `fresh=True`.
- Modified: `roadmap-repair` — `_repair_one` re-reads the stalled item with `fresh=True`.

## Impact
- Prevents `update_issue` and `apply_repair` from overwriting recent GitHub body edits using a stale brain cache entry.

## Feasibility
Both `store.issue` and `store.item` already support `*, fresh: bool = False`. Both new tests failed with `assert [False] == [True]` before the fix.

## Existing Tool Considered
Not applicable; passes the existing `fresh=True` parameter.
