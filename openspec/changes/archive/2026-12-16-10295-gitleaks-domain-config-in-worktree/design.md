# Design

## Decisions

- **Resolve the main checkout with `git rev-parse --path-format=absolute --git-common-dir`.** In a linked worktree it prints the `.git` folder of the main checkout. The script removes the trailing `/.git` and appends `.data/gitleaks/domain.toml`. In the main checkout it gives the same path as the own file.
- **Priority stays: the variable, then the own file, then the main checkout.** The fallback runs only when the variable is unset and the own file is empty or absent, so no existing setup changes.
- **The warning stays.** When no file is readable, the hook prints the same warning with the path it tried last and exits 0, as the requirement "A missing private config warns" says.
- **The proof is a command, not a test.** `docs/TESTING.md` says that a config file is proved by a command and not by a test that reads it, and the test suite refuses a real `sh`. Task 1.2 runs the hook in a scratch repository with a linked worktree.

## Rejected alternatives

- **Copy or link the file into each worktree.** It needs a step for each new worktree, and it leaves more copies of a private file.
- **Write the lookup as a `devops` command.** It adds a command, a test and a seam for 4 lines of shell that the hook already holds.
- **Make `devops devcontainer post-start` write the file in each worktree.** It does not run when a person or an agent runs `git worktree add`.
