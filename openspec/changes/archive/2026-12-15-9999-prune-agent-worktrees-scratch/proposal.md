# Proposal: Prune merged agent worktrees, branches, scratch, and root files (#9999)

## Why

Agent worktrees, their local branches, `.data/agent/scratch` entries, and untracked files in the repository root accumulate unboundedly on workstations. `devops repos worktrees prune` removed merged worktrees only when GitHub reported a merged pull request, kept local branches, did not age out `.data/agent/scratch`, and no pre-commit hook caught untracked root files.

## What Changes

- Extend `prune_worktrees` (`src/devops_cli/git/worktree_inventory.py`) to detect worktree tips that are ancestors of `origin/main` via `git merge-base --is-ancestor` (alongside merged pull requests) and delete each removed worktree's local branch (never deleting `main` or `master`).
- Add `src/devops_cli/git/agent_scratch.py` (`parse_scratch_max_age`, `prune_scratch`, `merge_scratch_into_report`) and wire `--scratch-max-age` (default `7d`, matching `DEFAULT_CLEAN_WORKSPACE_DAYS`) into `devops repos worktrees prune` for `--dry-run`, preview, and `--confirm`.
- Add local pre-commit hook `root-untracked-files` to `.pre-commit-config.yaml` failing commits when non-ignored untracked files exist in the repository root.
- Regenerate CLI/MCP documentation for `--scratch-max-age`.

## Impact

- `src/devops_cli/git/worktree_inventory.py`
- `src/devops_cli/git/agent_scratch.py`
- `src/devops_cli/commands/repos.py`
- `src/devops_cli/lang/en/help.py`
- `.pre-commit-config.yaml`
- `docs/CLI_REFERENCE.md`, `docs/commands/repos.md`, `docs/MCP_TOOLS.md`
- `tests/git/test_agent_worktrees_and_scratch_prune.py`, `tests/git/test_repos_worktrees.py`
