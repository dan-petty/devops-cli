## Why

`devops workspace clean` calls `_holds_more_than_data` in `src/devops_cli/core/cleanup.py`, which rejected any data directory containing a listed git worktree. Because managed agent worktrees live under `.data/agent/worktrees/` (`CONST_AGENT_WORKTREES_SUBPATH`), cleanup refused `.data` whenever any agent worktree existed, leaving stale reviews, logs, traces, benchmarks, and cache entries unpruned (#9948).

## What Changes

- Add `_is_managed_agent_worktree(worktree, data_dir)` in `src/devops_cli/core/cleanup.py` to recognize linked worktrees strictly inside the non-symlinked `data_dir / CONST_AGENT_WORKTREES_SUBPATH` directory.
- Update `_holds_more_than_data` to permit managed agent worktrees under `data_dir / CONST_AGENT_WORKTREES_SUBPATH` while still refusing `main_root`, worktrees inside any pruned subdirectory, unmanaged worktrees under `data_dir`, and `data_dir` itself being a worktree or worktree parent.
- Add tests in `tests/core/test_data_dir_worktrees.py` covering cleanup with agent worktrees from main and from an agent worktree, plus refusal when a worktree sits in a pruned subdirectory.

## Capabilities

### New Capabilities
- `workspace-cleanup`: Safety checks for `devops workspace clean` when pruning `PRUNED_SUBDIRECTORIES` of the data directory.

## Impact

- `src/devops_cli/core/cleanup.py`
- `tests/core/test_data_dir_worktrees.py`
