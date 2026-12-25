# Design

## Decisions

- **Go up from the main checkout to the nearest file.** `sync_gitleaks_domain_config` writes the file at `<workspace>/.data/gitleaks/domain.toml`. The search needs no name of the clone folder, because `repos.base_dir` is a setting that a person can change.
- **The priority stays: the variable, the own file, the main checkout, then the folders above.** No present setup changes.
- **In the folders above, the hook uses only a file that the same user owns (`[ -O file ]`).** The path can cross a folder that another user can write, such as `/tmp` or a shared folder. Without the test, a file of the user `nobody` in a scratch folder showed two failures (task 1.3 has the command of the first): an allowlist for all paths gave exit 0 with no warning, and a file with mode 0600, the mode that `sync_gitleaks_domain_config` writes, gave exit 1 for each commit of a person with no config. git has the same rule for a repository of another user (`safe.directory`). dash, bash and zsh have the test `-O`; POSIX does not define it, and a shell without it skips the file and warns.
- **The search starts at the main checkout, not at the worktree.** A worktree in `/tmp` therefore never reads a file from `/tmp`. A worktree in a workspace whose main checkout is outside still warns.
- **A missing config still warns and exits 0.** #8538 chose this for a fresh clone, a fork and the runner pod, which hold no private config. #11304 makes two scan commands fail when they read no file. This change follows the same direction, a scan that must not be skipped in silence, by finding the file that exists. The hook cannot tell a person without a config from a person with a wrong path, so it does not fail.
- **The loop ends when the path has no more `/`.** Git for Windows prints a path such as `C:/a/b`, which never becomes empty.
- **The proof is a command, not a test.** `docs/TESTING.md` says that a config file is proved by a command.

## Rejected alternatives

- **Exit 1 when no config is found.** It blocks each commit of an outside contributor.
- **Write the file in each clone.** It leaves more copies of a private file, and a new clone has none until the next start of the devcontainer.
- **Find the workspace with a `devops` command.** #10295 rejected a command for a few lines of shell.
- **Stop at a fixed folder, such as the home folder.** The workspace of a devcontainer is not below the home folder: it is `/workspaces/<name>`.

## Risks

- A file of another project of the same user in a folder above is used in place of the warning, and the nearest file hides one that is higher. `GITLEAKS_DOMAIN_CONFIG` overrides both.
- root does not use a file that another user owns. The hook then warns.
