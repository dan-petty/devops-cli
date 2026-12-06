# Design

## Decisions
- Use optional `repository: str = ""` on `DeferredPart` validated via `RepoRef` when non-empty. An empty value or the item's own repository keeps the item repository so existing replies remain valid.
- Store cross-repository parts in `refine.deferred` and `Moved to new items` as `<owner>/<name>#<n>`, keeping bare numbers for own-repository parts.
- Validate target repositories against `service.repos` (`repo_ref_or_none`) before calling `plan_intake`, and return `refine_deferred_refused` naming the repository and part title when absent.
- Use `Split from <owner>/<name>#<n>.` (`refine_deferred_split_from_repo`) on cross-repository issues.

## Rejected alternatives
- Require a structured `target_repo` object on `DeferredPart` (breaks existing replies and requires changing `src/devops_cli/ai/tasks/roadmap_refine_reply.md:26` beyond one optional `repository` key).
- Add a second `refine.deferred_repos` job record key alongside `RefineRecordKey.DEFERRED` (`src/devops_cli/roadmap/stores/store.py:193`), which splits one ordered list across two keys that can diverge.
- Transfer issues with `gh issue transfer` after `apply_intake` files them in the item repository (`src/devops_cli/roadmap/refine/refine.py`), which creates noise and leaves `refine.deferred` holding the old repository's issue number.
