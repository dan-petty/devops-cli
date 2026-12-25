# Design

## Decisions

1. **Read the files of Git.** `worktrees/<name>/gitdir` in the shared git directory names each linked worktree. The path can be relative to that folder (`worktree.useRelativePaths`). The guard reads one small file and one `.git` file for each worktree, and does not climb from it. With 300 worktrees this takes about 0.1 s.
2. **Skip what is no worktree of the repository.** The entry stays when a person deletes the folder, and another repository can lie at the path later. An entry counts only when the `.git` file at the path names this entry, or names a git directory that is gone. The second case is a worktree whose main checkout moved, and the safe side is the stop. A deploy can also run in a worktree whose own entry Git pruned. Its `.git` file still names the shared git directory, which lists the others.
3. **The deploying checkout comes first.** When it holds a state of its own, the guard returns before it looks at another checkout. The result is the same as before, and the usual deploy reads nothing more.
4. **The other worktrees come last in the list.** When the main checkout and a worktree both hold a state, the warning names the main checkout.
5. **The rule for an empty state file does not change.** A `terraform.tfstate` of zero bytes counts in each other checkout.

## Rejected alternatives

- **Start `git worktree list`.** The proposal gives the reason.
- **Look at the worktrees of the workspace too.** They belong to another repository, and their state is not the state of the clone.

## Risks

- A separate clone of the same repository is not found, as before.
- In a linked worktree of a submodule, the guard does not find the submodule. In the submodule, it finds the worktree. It also does not find the same submodule in another linked worktree of the main repository, because that one has a git directory of its own.
- The other checkouts do not find a worktree whose entry Git pruned, because Git does not name it any more.
- A project folder with its own `pyproject.toml` inside of a repository compares with no other worktree, as before.
