# Design

## Decisions
Reuse `devops_cli.roadmap.brain_store.entries_key` from `brain_weekly.entries_key` instead of formatting a key prefix directly.

## Rejected alternatives
- Hardcode `"roadmap:v1:brain-entries:"`: duplicates `brain_store.entries_key` and risks future drift.
