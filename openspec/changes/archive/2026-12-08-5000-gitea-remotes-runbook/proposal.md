# Proposal: #5000

## Why
Offline `git_fake` and `MockTransport` tests cannot test the live homelab Gitea Ingress, the Cloudflare Access bypass policy, tunnel large-pack behavior, or the workstation keyring integration (#5000, split from #1090).

## What Changes
- Add the live verification runbook at `docs/repos/gitea-remotes.md` documenting all nine live checks, exact CLI commands, expected pass results, failure diagnostics, and keyring prerequisites (`devops config set gitea.token`).

## Capabilities
- `gitea-remotes`: Documents the live Gitea remote verification procedure and agent/person handoff steps.

## Impact
- `docs/repos/gitea-remotes.md` (new hand-written runbook validated by `devops docs check` and `docs-check`).

## Feasibility
Verified against existing CLI command definitions in `docs/commands/repos.md` and `docs/commands/config.md` and confirmed zero runtime dependencies outside the post-merge devcontainer runbook.

## Existing Tool Considered
Reuses `devops docs check` (`docs-check` pre-commit hook) to validate every CLI command citation against the Typer command tree with zero custom verification code.
