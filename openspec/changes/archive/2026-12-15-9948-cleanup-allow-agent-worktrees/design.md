## Context

`cleanup_data_tier` prunes stale entries strictly inside `PRUNED_SUBDIRECTORIES` (`reviews`, `analysis`, `logs`, `traces`, `benchmarks`, `cache`). Managed agent worktrees live in `.data/agent/worktrees/`, outside every pruned subdirectory.

## Goals / Non-Goals

- **Goals:**
  - Allow `devops workspace clean` to prune stale entries in `.data/` when managed agent worktrees exist under `.data/agent/worktrees/` (whether invoked from main or from a managed agent worktree).
  - Keep every existing refusal for `main_root`, non-managed worktrees under `data_dir`, worktrees inside `PRUNED_SUBDIRECTORIES`, and `DEVOPS_CLI_DATA_DIR` pointing at a worktree or worktree parent.
- **Non-Goals:**
  - Pruning agent worktrees themselves (tracked in #9999).

## Decisions

- **Strict non-symlinked subpath check:** `_is_managed_agent_worktree` verifies `data_dir / CONST_AGENT_WORKTREES_SUBPATH` is not a symlink, resolves inside `data_dir`, and strictly encloses `worktree`. Because `CONST_AGENT_WORKTREES_SUBPATH` (`agent/worktrees`) is disjoint from `PRUNED_SUBDIRECTORIES`, cleanup can never touch an agent worktree.
- **Always refuse `main_root`:** `main_root.is_relative_to(data_dir)` stays unconditionally refused regardless of path layout.

## Risks / Trade-offs

- None: cleanup's directory traversal remains restricted to `PRUNED_SUBDIRECTORIES`, and `_holds_a_repository` continues to reject any git repository or worktree found inside any pruned subdirectory.
