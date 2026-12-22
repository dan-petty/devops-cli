# Proposal: #5000

## Why
The Gitea remotes verification runbook (`docs/repos/gitea-remotes.md`) did not match the refined prerequisites for checks 1, 2, 6, and 8.

## What Changes
- Update check 1 in `docs/repos/gitea-remotes.md`: a person runs it if `gitea.url` or `gitea.username` is unset because it writes the user configuration file; an agent runs it when both keys are set.
- Update check 2: require a current branch and an `origin` remote before seeding, and pass on `remote ok` with `yes` or `current`.
- Update check 6: run `devops repos sync` without `--no-pull` on a current checkout.
- Update check 8: a person runs it with a parentless commit (`git commit-tree HEAD^{tree}`) instead of `HEAD~1`.

## Capabilities
- `gitea-remotes-runbook`: Accurate prerequisites and verification commands.

## Impact
Documentation only. Operators and agents follow safe, repeatable commands when running the homelab verification.

## Feasibility
All CI checks on PR `#10981` passed and `devops docs check` passed.

## Existing Tool Considered
Updates the existing runbook in place with no new code.
