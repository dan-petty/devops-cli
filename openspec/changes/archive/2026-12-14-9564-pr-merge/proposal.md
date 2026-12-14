# Change: Add policy-guarded `devops pr merge`

## Why
Agents merge pull requests in `dan-petty/homelab` under the owner decision of 2026-11-27 (`dan-petty/homelab#538`), but `devops` had no merge command, so agents sent raw `devops gh api graphql` merge mutations that bypassed repository policy, head-commit, review-comment, and checks guards.

## What Changes
- Add `pr.merge.agent_repositories` (`list[str]`, default empty) in `src/devops_cli/config/settings.py`.
- Add `devops pr merge` (and alias `devops gh pr merge`) in `src/devops_cli/commands/pr.py` backed by `src/devops_cli/github/pr_merge.py` wrapping `gh pr merge --squash --match-head-commit` with repository policy, head SHA, review comment, checks, `--auto`, and `--dry-run` guards.
- Remove the two `by_design` `typed: merge` rows from `src/devops_cli/core/usage_hints.yaml` and update `command-telemetry` spec and tests.
- Supersede ADR 0037 with ADR 0074 (`docs/adr/0074-tool-commands-mirror-options-with-policy-guarded-pr-merge.md`), keeping `NEVER_WRAPPED` and mirror rules.
- Update `AGENTS.md`, `SECURITY.md`, `docs/SDLC.md`, `CONTRIBUTING.md`, ADR index, and generated `docs/CLI_REFERENCE.md`.

## Impact
- Affected specs: `pr-merge` (new), `command-telemetry` (modified)
- Affected code: `src/devops_cli/github/pr_merge.py`, `src/devops_cli/commands/pr.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/core/usage_hints.yaml`, `src/devops_cli/lang/en/help.py`
