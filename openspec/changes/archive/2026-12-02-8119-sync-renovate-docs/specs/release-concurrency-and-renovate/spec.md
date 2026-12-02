## REMOVED Requirements

### Requirement: Renovate updates on a fixed schedule within the CI cap
**Reason**: Replaced after `dan-petty/infra#318` and `dan-petty/infra#343` moved ecosystem groups to Renovate default scheduling and added duplicate-PR prevention rules across managers, workflow callers, and `copier`.
**Migration**: Follow `Renovate groups ecosystem and multi-manager updates without duplicate pull requests` below.

## ADDED Requirements

### Requirement: Renovate groups ecosystem and multi-manager updates without duplicate pull requests
The shared preset `github>dan-petty/infra//renovate/base` SHALL use time zone UTC, group non-major updates by ecosystem (`separateMinorPatch: true`), group multi-manager tools (`uv`, `ruff`, `rumdl`, `actionlint`), keep `dan-petty/github-workflows` callers on one minor/patch branch, and schedule `copier`, lock file maintenance, and high-churn images weekly on Monday (UTC).

#### Scenario: The preset and repository Renovate config pass strict validation
- **WHEN** `renovate-config-validator --strict --no-global .github/renovate.json` and `uv run devops openspec check` run
- **THEN** both commands exit 0

#### Scenario: Multi-manager updates open a single pull request per release
- **WHEN** `uv` updates across `.github/workflows/*.yml` and `Dockerfile`, or `dan-petty/github-workflows` updates across reusable workflow callers and the Copier template outside the Monday `copier` window
- **THEN** Renovate groups the cross-manager `uv` updates into one `uv` pull request and keeps `dan-petty/github-workflows` workflow callers on one branch without opening a mid-week duplicate `copier` pull request
