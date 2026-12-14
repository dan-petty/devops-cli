# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for missing-origin clones in `repos remotes` and `repos sync`, dead secondary remote survival, and stale-origin push suppression
  - Verification: `$ uv run pytest -n 4 tests/commands/test_repos_remotes.py tests/commands/test_repos_sync_gitea.py -q`
- [x] 1.2 Implement `SeedResult("no_origin")`, `fetch_all_remotes`, and resilient `_sync_single_repo` handling
  - Verification: `$ uv run pytest -n 4 tests/commands/test_repos_remotes.py tests/commands/test_repos_sync_gitea.py tests/commands/test_repos.py tests/git/test_git_operations.py -q`

## 2. Quality Gates

- [x] 2.1 Verify `ruff check`, `ruff format`, and `mypy --strict` pass on all modified files
  - Verification: `$ uv run mypy --strict src/devops_cli/git/operations.py src/devops_cli/git/__init__.py src/devops_cli/commands/repos.py src/devops_cli/gitea/remotes.py`
