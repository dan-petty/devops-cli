# Proposal: #5329

## Why
`devops gh branch-protection` manages classic GitHub branch protection only and fails its audit because `.github/branch-protection.yml` is absent and no managed repository uses classic protection. Owner decision 16 of `#5311` approves removing the group outright in favor of the `main` ruleset managed in `dan-petty/infra` (`tf/github/dan-petty`), read by `devops repos onboard` row 10 and the nightly `repos-drift` Job.

## What Changes
- Delete `src/devops_cli/github/branch_protection.py` and `tests/github/test_github_branch_protection.py`.
- Remove the `branch-protection` command group, subcommands (`audit`, `sync`), imports, and `HELP.gh.branch_protection_*` fields from `src/devops_cli/commands/gh.py` and `src/devops_cli/lang/en/help.py`.
- Rename `tests/github/test_gh_api_status_branch_protection_secrets_dry_run.py` to `tests/github/test_gh_api_status_secrets_dry_run.py`, removing only the classic branch-protection cases while keeping the remaining dry-run tests.
- Remove `"gh branch-protection audit"` from `tests/commands/test_cli_format_adoption.py`, update `src/devops_cli/config/constants.py`, rename and update the `command-dry-run-class` spec requirement, add a dated Status History line to ADR `0043`, and regenerate CLI documentation.

## Capabilities
### Modified Capabilities
- `command-dry-run-class`: Rename `gh-api-status-branch-protection-secrets-request-plans` to `gh-api-status-secrets-request-plans` and remove `gh branch-protection audit` and `gh branch-protection sync`.

## Impact
- `src/devops_cli/commands/gh.py`, `src/devops_cli/github/branch_protection.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/config/constants.py`
- `tests/github/test_github_branch_protection.py`, `tests/github/test_gh_api_status_secrets_dry_run.py`, `tests/commands/test_cli_format_adoption.py`
- `docs/CLI_REFERENCE.md`, `docs/commands/gh.md`, `docs/adr/0043-required-checks-and-main-ruleset-gate-merges.md`

## Feasibility
Verified on `origin/main`: `#7497` remains open, so ADR `0043` records both `tf/github/dan-petty` and `onboard` row 10 / `repos-drift` Job; Gitea `branch_protections` / `create_branch_protection` and merge-readiness `BlockerKind.BRANCH_PROTECTION` belong to separate features and stay intact.

## Existing Tool Considered
No open tool covers deleting dead code (`not-applicable` in `#5329`); ruleset reads use `devops tf plan tf/github/dan-petty`, `devops tf drift tf/github/dan-petty`, `devops repos onboard`, and the nightly `repos-drift` CronJob.
