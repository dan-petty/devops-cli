# Design

## Decisions

- Remove the ancestor rule. `_decide` in `src/devops_cli/git/worktree_inventory.py` asks only `merged_pull_of_commit` after the local state and the scope rule. That function accepts a pull request only when `pull.head_sha == tip`, so the pull request that put a commit on `main` does not make a new worktree removable.

## Rejected alternatives

- Keep a worktree only when the tip is equal to `origin/main`. A new worktree becomes a strict ancestor when `origin/main` moves: the case `behind-main` of `test_add_keeps_the_fresh_worktree_of_another_issue` removed `w-2337`.
- Keep the ancestor rule and skip an issue that has a claim. `scope_refusal` and `_decided_by_local_state` make no GitHub read, and the rule still removes a worktree with no claim.
- Keep the ancestor rule for a worktree older than a set age. git does not record that a session works in a worktree, and `dirty` is 0 for a session that wrote no file: the reproduction steps of #10332.
