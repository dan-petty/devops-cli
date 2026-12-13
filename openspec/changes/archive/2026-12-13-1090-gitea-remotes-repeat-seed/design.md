# Design

## Decisions

- **Replace the value list.** `git config --replace-all <key> ""` followed by `git config --add <key> '!devops repos gitea credential'` always leaves one pair. Proof: in a scratch repository, two runs of the pair gave `["", "!devops ..."]`, and a key with 4 values gave the same pair after one run (2026-12-13, git 2.55.0).
- **Old URL from the remote.** The old Gitea URL is the scheme, host and port of the `gitea` remote URL before `git remote set-url`, read with `httpx2.URL` and no hand parsing. The entries go only when that base differs from `gitea.url`. A remote URL that is not `http` or `https`, or that does not parse, names no helper key.
- **Exit code 5 is no error.** `git config --unset-all` exits with 5 for a key that is not set. Every other non-zero code raises, so the failure shows.
- **Unset first, then set the URL.** The old URL is the only sign of the old entries. If the command changed the URL first and the unset then failed, the next run would see the URL equal to the target and never remove the entries. The command reads the old URL, unsets the old key, and only then runs `git remote set-url`.
- **A git failure ends one clone.** `run_repos_remotes` catches `subprocess.CalledProcessError` per clone, like `GiteaError`: it prints the clone, the git call and the last lines of the git output, shows `error` in the table, goes on, and exits 1 at the end.
- **Sync follows the seed.** `devops repos sync` uses the same read (`git ls-remote --heads gitea` against `git rev-parse`) and pushes only a branch that differs. A sync that pushed each branch at each run would start the hooks of every clone at each run, for nothing.
- **The dry run keeps `planned`.** `git ls-remote` is one more request to the Gitea server. A dry run shows the plan and adds no request for the seed (#412), so it shows `planned` for each seed.
- **One push for all branches.** `_collect_branches_to_sync` already gives the default branch and the origin branches that match `gitea.github_branches`. The seed uses it, so `sync` and `remotes` name the same branches. One push runs the hooks once.
- **No push for a current branch.** The command reads the commits of Gitea with `git ls-remote --heads gitea` and those of origin with `git rev-parse`, and pushes only the branches that differ. Proof: a pre-push hook that exits 1 ran with `git push` of an up-to-date ref (2026-12-13). Without this step a second run starts every hook again, and a failing hook gives a false failed seed for a branch that Gitea holds. When `ls-remote` or `rev-parse` fails, the branch stays on the list, so the push shows the real cause.
- **The output of both streams.** The pre-push hook of the live clones wrote its report to standard output, and git wrote only `error: failed to push some refs` to standard error (`homelab` 2026-12-13: 47 lines against 2). The message takes the last 12 lines of standard output and standard error together, through `mask_secrets`.
- **The hook cause is a message, not a switch.** `a git hook of the clone failed` shows when standard error holds `failed to push some refs` and no `To <url>`, `remote:`, `fatal:`, `! [` or `src refspec` line. The text only names the cause. It changes no push.
- **A failed seed is an error of the run.** The row shows `failed`, the error text goes to standard error, the run goes on with the next clone, and the exit code is 1. The clone step warns, because the clone itself worked.

## Rejected alternatives

- **Skip the hooks of the seed push (`git push --no-verify`).** The reopen comment of #1090 asks for it. AGENTS.md rule 5 says "Never use `--no-verify`", and ADR 0043 sets the pre-push boundary, so an agent does not decide it. The question is #9763. Evidence: with the hook, `homelab` and `devops-cli` have no `main` on Gitea, and the table now says why.
- **`git config --unset-all` then two `--add` calls.** It takes three commands, and a failure between them leaves a clone with no helper. `--replace-all` is one write for the first value.
- **Always push, and ignore `Everything up-to-date`.** Rejected, because git runs the pre-push hook for an up-to-date ref (hook that exits 1: `HOOK-RAN`, exit 1), so a second run would run every hook and could fail for no change.
- **Parse the stderr of git for a hook name.** A hook can print any text, so the command names no hook. It prints the output and says only that a hook failed.
- **Skip a clone with no `origin` remote.** Rejected: a clone that cannot seed is a failed seed, and a skip would hide it again.
