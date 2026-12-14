# Proposal: #9809

## Why
Live checks 2, 3, and 6 of `#5000` exposed two defects in `devops repos remotes` and `devops repos sync`:
1. A clone with no `origin` remote has nothing to seed, yet both commands try `git push gitea refs/remotes/origin/main:refs/heads/main`, failing with `src refspec ... does not match` and exiting 1.
2. `devops repos sync` aborts on the first failed `git fetch`, so one dead secondary remote (such as a deleted private fork) stops fetching `origin` and prevents pushing `origin/main` to Gitea.

## What Changes
- In `src/devops_cli/gitea/remotes.py`: detect missing `origin` remote in `ensure_clone_remotes` (return `SeedResult("no_origin")` with table cell `no origin`, no push, exit 0) and in `sync_repo_to_gitea` (print `<label>: no origin`, no push, return `True`).
- In `src/devops_cli/git/operations.py`: add `fetch_all_remotes(repo_dir)` which fetches every remote with `--prune` and collects per-remote `GitOperationError` entries instead of aborting on the first failure.
- In `src/devops_cli/commands/repos.py`: use `fetch_all_remotes` in `_sync_single_repo`, report each failed remote by name, keep exit code 1 when any fetch fails, continue pulling and pushing to Gitea when `origin` fetched cleanly, and skip the Gitea push when `origin` fetch failed.
- Add failing-first TDD tests in `tests/commands/test_repos_remotes.py` and `tests/commands/test_repos_sync_gitea.py`.

## Capabilities
- `gitea-remotes`: Skip seeding/pushing clones that lack `origin`, and continue fetching and syncing when a non-`origin` remote fetch fails.

## Impact
- `src/devops_cli/git/operations.py`, `src/devops_cli/git/__init__.py`
- `src/devops_cli/commands/repos.py`
- `src/devops_cli/gitea/remotes.py`
- `tests/support/gitea_clone.py`, `tests/commands/test_repos_remotes.py`, `tests/commands/test_repos_sync_gitea.py`

## Feasibility
Confirmed against the live `#5000` run output and verified with 147 passing unit tests (`test_repos_remotes.py`, `test_repos_sync_gitea.py`, `test_repos.py`, `test_git_operations.py`), `ruff`, and `mypy --strict`.

## Existing Tool Considered
The alternatives check of 2026-12-14 recorded `none`: searches found multi-remote git CLIs and libraries that only list or fetch remotes and do not provide the `no origin` row, per-remote failure tolerance, or exit-status contract of `devops repos remotes` and `devops repos sync`.
