# Design: Intake failed Renovate uv.lock pull requests (#8847)

## Context

Renovate already runs `uv lock` and writes the dependency conflict output into the `renovate/artifacts` check run.

## Decisions

- Read the failed `renovate/artifacts` check run via the GitHub REST Checks API instead of re-running `uv lock` locally.
- Use hidden comment marker `<!-- devops-roadmap-renovate-artifacts -->` on the pull request for idempotency across stateless scheduled runs.
- Match existing open issues by PEP 503 normalized package names before filing a new `fix(deps)` candidate through `intake_candidate`.
- Schedule every 6 hours in `.github/workflows/renovate-artifacts.yml` with least-privilege `GITHUB_TOKEN` permissions (`contents: read`, `checks: read`, `issues: write`, `pull-requests: write`).
