# Gitea remotes live verification runbook

This runbook defines the nine live checks for homelab Gitea remotes, Cloudflare Access bypass, and keyring credential storage (#5000, split from #1090). Offline `git_fake` and `MockTransport` unit tests cannot reach the live Gitea Ingress at `https://git.example.com`, unlock the workstation keyring, or verify pushes through the Cloudflare tunnel.

## Prerequisites (a person before the live run)

The workstation keyring starts locked in each container session, and only a person knows the secret token.

1. Unlock the workstation keyring (`gnome-keyring`).
2. If `gitea.token` is not stored yet, run:

   ```sh
   devops config set gitea.token
   ```

   Enter the personal access token at the hidden prompt so `devops` stores it in the keyring under `gitea_token` rather than any config file.

3. Make sure the token has these scopes. Gitea shows the scopes when you create the token under the user settings, in the section Applications.

   | Scope | Why `devops repos remotes` needs it |
   | :--- | :--- |
   | `write:repository` | Create a repository, set its default branch and create branch protections. |
   | `write:organization` | Create the organization of a clone when it does not exist yet. |
   | `write:user` | Create a repository under the user login. This is the case when the owner of the clone has the same name as the Gitea login. The call is `POST /user/repos`. A token without this scope fails with HTTP 403. |

## Nine live checks

Run checks 1 through 9 in sequence from the devcontainer after the pull request merges and record every output verbatim on issue #5000.

| # | Check | Command | Pass result | Failure note |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Connect and verify credentials (person if `gitea.url` or `gitea.username` is unset) | `devops repos gitea connect --context <context>` | Exits 0 and prints the discovered `https://` URL, Gitea login, and server version; saves `gitea.url` and `gitea.username` without storing `gitea.token`. A person runs this check when either key is unset because it writes the user configuration file; an agent runs it when both keys are already set. | If keyring is locked or missing `gitea.token`, stop and ask the owner to unlock the keyring and run `devops config set gitea.token`. If HTTP 302 or `cf-mitigated: challenge` occurs, check the `homelab-public-ip-bypass` Cloudflare Access policy. |
| 2 | Configure remotes and protections | `devops repos remotes` | Exits 0 and reports every clone under `repos/` with `remote ok` and both `origin` and `gitea` remotes, missing organizations/repos created, branch protections applied, and `yes` or `current` in the `seeded` column. Each clone must hold a current branch and an `origin` remote before the seed. | Check Kubernetes context reachability, Gitea API scopes on the token (HTTP 403), or remote URL mismatch if a clone skips `gitea`. When the `seeded` column shows `failed`, the command exits 1 and prints the last lines of the git output. A message that says a git hook of the clone failed means that a hook of the clone, such as `pre-push`, stopped the seed push. Fix the cause that the hook names, then run the command again. |
| 3 | Idempotent second run | `devops repos remotes` | Exits 0, prints no created org, repo, or remote rows, shows `current` in the `seeded` column, starts no push, and leaves one pair of `credential.<url>.helper` entries in each clone (`git config --get-all credential.<url>.helper` prints two lines). | Inspect Gitea repository ownership or casing mismatch if the second run attempts creation again. |
| 4 | Push and delete topic branch via HTTP | `GIT_TERMINAL_PROMPT=0 git push -u gitea HEAD:refs/heads/try/remote-check && GIT_TERMINAL_PROMPT=0 git push gitea :refs/heads/try/remote-check` | Both push and delete exit 0 without prompting for credentials (`GIT_TERMINAL_PROMPT=0`). | Failure indicates credential helper misconfiguration, missing write permission on the Gitea repository, or tunnel auth challenge. |
| 5 | Largest clone push through tunnel | `devops repos remotes` (seed step on largest repository) | Largest repository seeds `main` to `gitea` cleanly through the tunnel without HTTP 413/504 or proxy timeout. | If large pack upload fails, check Cloudflare tunnel or Ingress client body / proxy timeout limits. |
| 6 | Sync remotes without force | `devops repos sync` | Exits 0 on a current checkout without `--no-pull` and makes `origin/main` and `gitea/main` point to the identical commit SHA across clones. A second run starts no push: a branch that Gitea holds at the same commit stays out of the push, so the hooks of the clone do not run for nothing. | Inspect non-fast-forward rejection if `gitea/main` diverged from `origin/main`; never force-push `main`. |
| 7 | Worktree on branch pushed to both remotes | `git worktree add ../wt-gitea-check -b try/worktree-check && GIT_TERMINAL_PROMPT=0 git -C ../wt-gitea-check push -u origin try/worktree-check && GIT_TERMINAL_PROMPT=0 git -C ../wt-gitea-check push -u gitea try/worktree-check` | Worktree creation succeeds and non-interactive push succeeds to both `origin` and `gitea` (clean up branch and worktree afterwards). | Verify relative worktree gitdir and credential helper resolution inside linked worktrees on failure. |
| 8 | Protected branch force-push refusal (person) | `orphan=$(git commit-tree HEAD^{tree} -m "check 8") && GIT_TERMINAL_PROMPT=0 git push --force gitea "$orphan":main` | A person runs this check with a parentless commit (stop if the commit would descend from `main`; `HEAD~1` is a fast-forward when Gitea `main` is behind). Exits non-zero with remote rejection from Gitea branch protection; `gitea/main` stays unchanged. | Treat any exit code 0 here as a P1 protection defect: inspect row 2 branch protection rules immediately. |
| 9 | Token absent from config files | `rg -n "gitea_token|token" ~/.config/devops-cli/ config.yaml .git/config` (inspecting files) | No literal token value appears in `config.yaml`, git remote configs, or any tracked/untracked config file. | Rotate `gitea.token` immediately and purge the file if a secret literal is ever written outside the keyring. |

## Cleanup after check 7

```sh
git worktree remove ../wt-gitea-check
GIT_TERMINAL_PROMPT=0 git push origin :try/worktree-check
GIT_TERMINAL_PROMPT=0 git push gitea :try/worktree-check
```
