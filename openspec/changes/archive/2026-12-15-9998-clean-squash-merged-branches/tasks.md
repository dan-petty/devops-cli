# Tasks

- [x] Add failing tests in `tests/git/test_branch_clean.py` for squash-merged gone branches, kept reasons (`worktree`, `backup-name`, `not-proven-merged`), config lock retry, and CLI output.
- [x] Add `head_ref` to `CommitPull` (`src/devops_cli/github/client.py`).
- [x] Implement `src/devops_cli/git/branch_clean.py` and wire `clean_branches` into `devops branches clean`.
- [x] Regenerate `docs/commands/branches.md` and verify tests, `mypy`, and `devops docs check` pass.
