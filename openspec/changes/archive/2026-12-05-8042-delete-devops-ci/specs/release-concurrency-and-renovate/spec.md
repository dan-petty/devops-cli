## MODIFIED Requirements

### Requirement: Release workflow requests owner review and Renovate avoids per-package automerge opt-outs
The job `Release / Release Please`, which `.github/workflows/release.yml` calls from the library `github-workflows`, SHALL use the release App token in its step `Request review on the release pull request` to request `dan-petty` on open release pull requests when the author is not `dan-petty` and `dan-petty` is not already requested. `.github/renovate.json` SHALL NOT override `automerge` to `false` on package rules, so approved updates merge automatically once checks pass.

#### Scenario: Release workflow and Renovate config pass validation
- **WHEN** a person or CI runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` and `renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** both commands exit 0

### Requirement: The release runs do not overlap
`.github/workflows/release.yml`, the render of the repository template, SHALL put each run in the concurrency group `release` with `cancel-in-progress: false`. No job of `publish.yml` SHALL set that group, because the run holds it until `publish.yml` ends.

#### Scenario: A push during a release run
- **WHEN** a commit is pushed to `main` while a `Release` run publishes
- **THEN** the live check `devops gh run list --workflow release.yml --limit 5` shows the later run as waiting until the earlier run ends

#### Scenario: The workflows pass their checks
- **WHEN** a person runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** both commands exit 0

### Requirement: Renovate groups ecosystem and multi-manager updates without duplicate pull requests
The shared preset `github>dan-petty/infra//renovate/base` SHALL use time zone UTC, group non-major updates by ecosystem (`separateMinorPatch: true`), group multi-manager tools (`uv`, `ruff`, `rumdl`, `actionlint`), keep `dan-petty/github-workflows` callers on one minor/patch branch, and schedule `copier`, lock file maintenance, and high-churn images weekly on Monday (UTC).

#### Scenario: The preset and repository Renovate config pass strict validation
- **WHEN** `renovate-config-validator --strict --no-global .github/renovate.json` and `uv run pre-commit run openspec-validate --all-files` run
- **THEN** both commands exit 0

#### Scenario: Multi-manager updates open a single pull request per release
- **WHEN** `uv` updates across `.github/workflows/*.yml` and `Dockerfile`, or `dan-petty/github-workflows` updates across reusable workflow callers and the Copier template outside the Monday `copier` window
- **THEN** Renovate groups the cross-manager `uv` updates into one `uv` pull request and keeps `dan-petty/github-workflows` workflow callers on one branch without opening a mid-week duplicate `copier` pull request
