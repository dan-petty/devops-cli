# Tasks

## 1. Behavior

- [x] 1.1 Update and add failing tests in `tests/git/test_repos_worktrees_reclaim_scope.py` for `.data/agent/scratch/` removal and named ignored data refusals
  - Verification: `$ uv run pytest tests/git/test_repos_worktrees_reclaim_scope.py -q`
- [x] 1.2 Add `.data/agent/scratch` to `CONST_WORKTREE_REGENERABLE_PATHSPECS`, implement `ignored_data_files`, and include file names in `scope_refusal`
  - Verification: `$ uv run devops ci test tests/git/test_repos_worktrees_reclaim_scope.py tests/git/test_repos_worktrees.py`

## 2. Documents

- [x] 2.1 Update `repos-worktrees-prune` and `repos-worktrees-add` OpenSpec deltas
  - Verification: `$ uv run devops openspec check`
