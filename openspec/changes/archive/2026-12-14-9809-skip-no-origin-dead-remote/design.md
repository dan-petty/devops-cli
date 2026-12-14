# Design: #9809

## Decisions

1. **Detect missing `origin` without extra git subprocesses**: `_ensure_remote_git_config` already runs `git -C <dir> remote -v`; return `(remote_action, has_origin)` so `ensure_clone_remotes` returns `SeedResult("no_origin")` (cell `"no origin"`, not an error) when `origin` is absent. In `sync_repo_to_gitea`, check `"origin" not in remotes` from the existing `git remote` output, print `<label>: no origin`, and return `True`.
2. **Per-remote resilient fetch**: Keep `fetch_all` intact for existing callers and add `fetch_all_remotes(repo_dir) -> dict[str, GitOperationError]` so `_sync_single_repo` fetches every remote, prints each failed remote by name, keeps exit status 1 when any fetch fails, and skips `pull_tracking` and `sync_repo_to_gitea` only when `"origin"` is in `fetch_errors`.
3. **Preserve stale-origin guard**: When `origin` fails to fetch, `origin/main` is stale so `sync_repo_to_gitea` does not run, while other remotes are still fetched so their status stays visible.
