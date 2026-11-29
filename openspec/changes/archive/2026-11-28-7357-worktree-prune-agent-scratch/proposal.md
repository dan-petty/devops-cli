# Proposal: #7357

## Why

`devops repos worktrees prune` refuses merged worktrees that hold only `.data/agent/scratch/` files written under AGENTS.md rule 12, and its ignored-data refusal prints only the count without naming the offending files.

## What Changes

- Exclude `.data/agent/scratch` in `CONST_WORKTREE_REGENERABLE_PATHSPECS` (`src/devops_cli/config/constants.py`), alongside `.data/rag` and `**/.hypothesis/**`.
- Add `ignored_data_files` and include offending file names in `scope_refusal` (`src/devops_cli/git/worktree_inventory.py` and `src/devops_cli/lang/en/messages.py`).
- Update `repos-worktrees-prune` and `repos-worktrees-add` specs and `tests/git/test_repos_worktrees_reclaim_scope.py`.

## Capabilities

- `repos-worktrees-prune`: Treat `.data/agent/scratch/` as regenerable scratch during prune and reclaim, and name the non-regenerable ignored files in the refusal reason.
- `repos-worktrees-add`: Align the reclaim scope scenarios with `.data/agent/notes/note.md` and the file-named refusal reason.

## Impact

- Modified files: `src/devops_cli/config/constants.py`, `src/devops_cli/git/worktree_inventory.py`, `src/devops_cli/lang/en/messages.py`, `tests/git/test_repos_worktrees_reclaim_scope.py`.
- No new external dependencies.

## Feasibility

Confirmed in `src/devops_cli/config/constants.py:798-818` (`CONST_WORKTREE_REGENERABLE_PATHSPECS` already excludes `.data/rag` and `.hypothesis`, but omits `.data/agent/scratch`) and `src/devops_cli/git/worktree_inventory.py:243-306` (`scope_refusal` formats only count).

## Existing Tool Considered

None. The alternatives check of `2026-11-26` in #7357 recorded verdict `none`: adding one pathspec and formatting the path list returned by `git ls-files` stays inside the existing function without external tools (~10k tokens, ~2 hours).
