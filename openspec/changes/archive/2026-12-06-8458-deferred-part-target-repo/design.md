# Design

## Decisions
- Use optional `repository: str = ""` on `DeferredPart` validated via `RepoRef` when non-empty. An empty value keeps the item repository so existing replies remain valid.
- Store cross-repository parts in `refine.deferred` and `Moved to new items` as `<owner>/<name>#<n>`, keeping bare numbers for own-repository parts.
- Validate target repositories against `service.repos` before calling intake, and return `refine_deferred_refused` naming the repository and part title when absent.
- Use `Split from <owner>/<name>#<n>.` (`refine_deferred_split_from_repo`) on cross-repository issues.

## Rejected alternatives
- Require a structured `target_repo` object on `DeferredPart` (breaks existing replies and prompt compatibility).
- Add a second `refine.deferred_repos` job record key (splits one ordered list across two keys that can diverge).
- Transfer issues with GitHub after creation in the wrong repository (creates noise and stale links).
