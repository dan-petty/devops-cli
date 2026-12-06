# Proposal: #8453

## Why
The repository keeps the GitHub Copilot cloud agent disabled (#5147), so `.github/workflows/copilot-setup-steps.yml` has no user while still running on pull requests and pushes and requiring dependency maintenance.

## What Changes
Delete `.github/workflows/copilot-setup-steps.yml`, remove the Copilot branch exception from the `branch-name` hook in `.pre-commit-config.yaml` and `CONTRIBUTING.md`, add a test in `tests/git/test_branch_form.py` verifying that Copilot branches are refused, record the stale citation in `docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md`, and update the `branch-name-hook`, `ci-gate-rows`, and `ci-openssf-scorecard` specs. Keep `.github/copilot-instructions.md` as a canonical agent rules source.

## Capabilities
- `branch-name-hook`
- `ci-gate-rows`
- `ci-openssf-scorecard`

## Impact
Stops redundant workflow runs and maintenance on PRs and pushes without affecting local hooks, devcontainers, or Claude Code / Gemini CLI agent workflows. Also obsoletes open issue #5428.

## Feasibility
Confirmed via `git grep` across the repository: `.github/workflows/copilot-setup-steps.yml` is the only Copilot workflow, and its active references live in `.pre-commit-config.yaml`, `CONTRIBUTING.md`, `tests/git/test_branch_form.py`, ADR 0010, and the three OpenSpec capabilities above.

## Existing Tool Considered
Alternatives check recorded `not-applicable` (`type/infra`, `ci`, no model call, no external tool builds/deletes repository-local workflow and hook definitions).
