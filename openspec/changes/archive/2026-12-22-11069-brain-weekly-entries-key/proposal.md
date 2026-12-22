# Proposal: #11069

## Why
`brain_weekly.entries_key(repo)` concatenated `CONST_VALKEY_ROADMAP_PREFIX` (`"valkey:roadmap:v1"`) directly with `"brain-entries:{repo}"`, producing `"valkey:roadmap:v1brain-entries:<owner>/<name>"` instead of `"roadmap:v1:brain-entries:<owner>/<name>"`.

## What Changes
- Delegate `brain_weekly.entries_key(repo)` to `brain_store.entries_key(repo)` (`src/devops_cli/roadmap/brain_weekly.py`).
- Assert the exact key string `"roadmap:v1:brain-entries:<repo>"` in `tests/roadmap/test_brain_weekly.py`.

## Capabilities
- `project-brain-insights-api`: weekly brain entries use the canonical `roadmap:v1:brain-entries:<owner>/<name>` key.

## Impact
Fixes the key prefix and separator for weekly brain writes so they match `brain_store.entries_key` and the `brain` ACL pattern `~roadmap:v1:brain-*`.

## Feasibility
Reproduced in `tests/roadmap/test_brain_weekly.py` before the fix.

## Existing Tool Considered
None. Reuses the existing `brain_store.entries_key` helper. Estimated cost: about 1,500 tokens and 10 minutes.
