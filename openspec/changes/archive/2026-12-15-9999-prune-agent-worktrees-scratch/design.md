# Design: Merged branch deletion, scratch aging, and root-file pre-commit hook (#9999)

## Context

- `devops repos worktrees prune` already enforces the managed folder boundary (`.data/agent/worktrees`), lock checks, dirty checks, and `--dry-run` / `--confirm` safety.
- Local branches remained after worktree removal, fast-forward/merge-commit ancestors of `origin/main` required a GitHub lookup, `.data/agent/scratch` had no age limit, and untracked root files had no pre-commit guard.

## Decisions

1. Check `git merge-base --is-ancestor <tip> origin/main` before querying GitHub for a merged pull request; keep squash-merged PR lookup via `merged_pull_of_commit`.
2. Delete the removed worktree's local branch (`git branch -D`) after `git worktree remove` succeeds, skipping `main` and `master`.
3. Walk `<repo_root>/.data/agent/scratch` with `os.scandir` in `src/devops_cli/git/agent_scratch.py`, refusing paths outside `.data/agent/` and removing entries older than `--scratch-max-age` (default `7d` from `DEFAULT_CLEAN_WORKSPACE_DAYS`).
4. Add `root-untracked-files` in `.pre-commit-config.yaml` using `git ls-files --others --exclude-standard | grep -v '/'` so git itself evaluates `.gitignore`.
