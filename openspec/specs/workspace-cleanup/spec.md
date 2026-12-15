# workspace-cleanup Specification

## Purpose

Safety checks and pruning rules for `devops workspace clean` when removing stale entries from `PRUNED_SUBDIRECTORIES` of the workspace data directory.

## Requirements

### Requirement: Workspace clean permits managed agent worktrees under the data directory

`cleanup_data_directory` and `cleanup_data_tier` SHALL allow pruning `PRUNED_SUBDIRECTORIES` of the configured data directory when linked git worktrees exist strictly inside its non-symlinked `agent/worktrees` directory, leaving every managed agent worktree untouched. They SHALL still raise `SecurityError` when `data_dir` is a worktree, encloses `main_root`, encloses an unmanaged worktree, or holds a worktree inside a pruned subdirectory.

#### Scenario: Cleanup prunes stale logs while an agent worktree exists
- **WHEN** a repository has a linked worktree under `.data/agent/worktrees/` and a stale file under `.data/logs/`
- **THEN** `cleanup_data_tier` removes the stale file under `.data/logs/`
- **AND** files inside the agent worktree remain intact

#### Scenario: Cleanup runs from inside a managed agent worktree
- **WHEN** `cleanup_data_tier` runs with its working directory inside a linked worktree under `.data/agent/worktrees/`
- **THEN** it resolves the workspace `.data/` directory and prunes stale files under `.data/logs/`

#### Scenario: Cleanup refuses a worktree inside a pruned subdirectory
- **WHEN** a linked worktree exists under `.data/logs/`
- **THEN** `cleanup_data_tier` raises `SecurityError` and prunes nothing
