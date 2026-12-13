# Proposal: #1090

## Why

#1090: `devops repos remotes` is not safe to repeat, and it hides a failed seed. A live run on 2026-12-13 left two clones with no `main` on Gitea (`homelab` and `devops-cli`). The pre-push hook of each clone stopped the seed push. The table showed a dash and the command exited 0. Two runs also gave four `credential.<url>.helper` entries in a clone, and a change of the Gitea URL left the entries of the old URL in place.

## What Changes

- The helper entries: the command replaces the whole value list of `credential.<gitea.url>.helper` (`git config --replace-all`, then `--add`). A second run keeps one pair, and a clone with duplicates from an older run is repaired.
- The old URL: when the `gitea` remote moves to another address, the command unsets `credential.<old-url>.helper`. The command unsets the entries before it changes the remote URL, so a failed unset leaves the old URL and the next run tries again. A key that is not set (git exit code 5) is no error. Any other git failure ends the work of that clone only: the command names the clone and the cause, goes on with the later clones, shows the table and exits 1.
- The seed: the command pushes the default branch and each origin branch that `gitea.github_branches` matches, in one push. It starts no push for a branch that Gitea already holds at the same commit, because git runs the pre-push hook also when every ref is up to date. `devops repos sync` follows the same rule: with the hooks on every push, a sync that pushed every branch at each run would start the hooks of each clone for nothing.
- A failed seed: the table shows `failed`, the command prints the last 12 lines of the output of git (the hook writes to standard output, git writes its errors to standard error, secrets masked), says so when a hook of the clone stopped the push, and exits 1 after the last clone. The step of `devops repos clone` prints the same text as a warning.
- Documents: the runbook of the live checks and the help of `devops repos remotes` name the token scopes `write:repository`, `write:organization` and `write:user`.
- The change fits one pull request. The question whether the seed push runs the hooks of the clone is not part of it: the hooks run, as on any push (#9763).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `gitea-remotes`: new requirements for the failed seed and for the seed of a branch that Gitea holds; the requirements for the helper entries and for the removal of the old entries are tighter.

## Impact

- `src/devops_cli/gitea/remotes.py`, `src/devops_cli/commands/repos.py` (help text and the clone step), `src/devops_cli/config/constants.py`.
- `devops repos remotes` exits 1 where it exited 0 before: for a clone with a failed seed, a clone with no `origin` remote included. A git call that fails in one clone no longer ends the run with no table.
- `docs/repos/gitea-remotes.md`, `docs/commands/repos.md` (generated).

## Feasibility

Read on 2026-12-13 with git 2.55.0 and Gitea 28.4.0 (`GET /api/v1/version`):

- `git config --add` twice on the same key gives 4 values. `git config --replace-all <key> ""` then `git config --add <key> '!devops repos gitea credential'` gives 2 values, also on a key that holds 4. `git config --unset-all` of a key that is not set exits with 5.
- A pre-push hook that prints `HOOK-RAN` and exits 1 runs also when `git push` has nothing to push, and the push exits 1.
- A failed hook leaves only `error: failed to push some refs to '<url>'` in standard error. A refusal by the remote adds a `To <url>` line and a `! [remote rejected]` line. A missing source ref prints `error: src refspec ... does not match any`.
- The live run of `devops repos remotes` over 13 clones: 10 show `current`. `homelab` shows the output of `ansible-lint` (standard output of the hook) and `devops-cli` shows the `branch-current` hook. `gdot-local-dev` has no `origin` remote, so `refs/remotes/origin/main` does not exist.
- The reopen comment of #1090 says that a seed must not run the hooks. Git has one way to skip a hook on a push, `--no-verify`, which AGENTS.md rule 5 forbids and ADR 0043 bounds. This change does not take that owner decision (#9763).

## Existing Tool Considered

git: `git config --replace-all`, `--unset-all`, `git ls-remote` and `git rev-parse` do each step. GitPython is not used here, because every git start goes through the process runner (docs/TESTING.md, git seam). No library covers a credential helper list or a seed push, so nothing is built that git does not already do.
