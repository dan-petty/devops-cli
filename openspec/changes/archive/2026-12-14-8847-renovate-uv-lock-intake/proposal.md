# Proposal: Intake failed Renovate uv.lock pull requests (#8847)

## Why

When a Renovate pull request fails `renovate/artifacts` because `uv lock` finds no dependency solution, Renovate leaves the pull request open and failing until someone inspects it manually.

## What Changes

- Add `src/devops_cli/roadmap/renovate_artifacts.py` to scan open `dan-petty-renovate[bot]` pull requests with failed `renovate/artifacts` checks mentioning `uv.lock`, extract the conflicting package pair and error text, skip already-marked pull requests, reuse matching open issues, or file one `fix(deps)` candidate through roadmap intake and comment the issue link.
- Register `devops roadmap renovate-artifacts` with `--repo` and `--dry-run`.
- Add scheduled workflow `.github/workflows/renovate-artifacts.yml` running every 6 hours.

## Impact

- Automates turning failed Renovate `uv.lock` conflict checks into tracked `fix(deps)` roadmap items without duplicate filings.
