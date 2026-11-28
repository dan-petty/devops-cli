# Proposal: #7506

## Why
`brain_sync._copy_changed` in `src/devops_cli/roadmap/brain_sync.py` writes only issues that changed since the watermark. When an item's tool or check timestamp changes, unchanged items in its previous or current tool keep stale `near` lists until each of those items changes itself or its 45-day TTL expires, causing `read_digest` to report items from other tools as same-tool neighbours.

## What Changes
- Read each changed item's existing entry from `BrainIndex` before writing so `_copy_changed` learns its previous `tool_id`.
- Rewrite stored entries of unchanged items in both the previous tool (before overwriting the changed item) and current tool whenever their stored `near` list differs from `checks.related(...)`.
- Deduplicate neighbour writes per round and count only changed issues toward `limit`, keeping the watermark behind any incomplete unit when the store fails.

## Capabilities
- `project-brain/index`: Keep stored `near` lists consistent across tool and check-time changes without extra writes or counting neighbours against the round limit.

## Impact
- `src/devops_cli/roadmap/brain_sync.py`: Adds `_changed_batch`, `_repair_tool_neighbours`, `_copy_unit`, and `_Checks.tool_members`.
- `tests/roadmap/test_brain_sync.py`: Adds regression tests for old/new tool near lists, check-time ordering, digest consistency, single write per neighbour, issue-count limit preservation, and store failure recovery.

## Feasibility
Confirmed in `src/devops_cli/roadmap/brain_sync.py:174` and verified via reproducing tests in `tests/roadmap/test_brain_sync.py`.

## Existing Tool Considered
Alternatives check verdict `none`; reused `BrainIndex.items` and `_copy_one` in `devops_cli.roadmap.brain_sync`.
