# Design: #9209 — Clone-backed `path_changed_at`

## Context

- `GitHubRoadmapStore` lives for a single command or Service round and caches path timestamps in `_path_changes`.
- `_run_refine_adapter` owns the synced lane clone `source` before calling `plan_refine`.

## Decisions

1. **Attach clone path on `GitHubRoadmapStore`.** Add `clone_path` to `__init__` and `set_clone_path` so `_run_refine_adapter` attaches `source` without changing the `RoadmapStore` protocol or `refine.py` call sites.
2. **Literal pathspecs on the default branch ref.** Resolve `refs/remotes/origin/HEAD` once per attached clone (falling back to `HEAD` when no remote-tracking HEAD exists) and invoke `git --literal-pathspecs log -1 --format=%cI <ref> -- <path>`, parsing ISO-8601 output as UTC and returning `None` when empty.
3. **Fallback when unattached.** Preserve the `gh api` commits listing when `clone_path` is `None` (CLI use and non-clone rows).
