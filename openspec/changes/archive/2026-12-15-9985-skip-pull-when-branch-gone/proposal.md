# Proposal: #9985

## Why
`devops repos sync` failed when a clone was checked out on a local branch whose remote branch had been deleted after merge, because `pull_tracking` ran `git pull <remote> <branch>` and hit `fatal: couldn't find remote ref`.

## What Changes
- Add `gone_upstream_branch(repo_dir)` in `src/devops_cli/git/operations.py` (exported from `src/devops_cli/git/__init__.py`) to detect `[gone]` upstream tracking state via `git for-each-ref --format=%(upstream:track)`.
- In `_sync_single_repo` (`src/devops_cli/commands/repos.py`), skip `pull_tracking` when `gone_upstream_branch` returns a branch name, report the clone and branch as `on a branch whose remote is gone`, leave the checkout and local branch untouched, and exit 0.
- Document this behavior in `devops repos sync` help text and regenerate CLI reference docs.
- Add a real local-remote regression test in `tests/commands/test_repos.py`.

## Capabilities
- `git-sync`: skip pulling branches whose remote tracking branch is gone.

## Impact
- `src/devops_cli/git/operations.py`, `src/devops_cli/git/__init__.py`, `src/devops_cli/commands/repos.py`, `docs/commands/repos.md`, `docs/CLI_REFERENCE.md`, `tests/commands/test_repos.py`.

## Feasibility
Confirmed against `src/devops_cli/git/operations.py:335` and `src/devops_cli/commands/repos.py:371`.

## Existing Tool Considered
Uses `git for-each-ref --format=%(upstream:track)` directly; adding the check and warning takes about 4k tokens and 20 minutes.
