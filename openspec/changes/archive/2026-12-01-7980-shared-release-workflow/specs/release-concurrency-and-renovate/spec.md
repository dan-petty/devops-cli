## ADDED Requirements

### Requirement: The release runs do not overlap
`.github/workflows/release.yml`, the render of the repository template, SHALL put each run in the concurrency group `release` with `cancel-in-progress: false`. No job of `publish.yml` SHALL set that group, because the run holds it until `publish.yml` ends.

#### Scenario: A push during a release run
- **WHEN** a commit is pushed to `main` while a `Release` run publishes
- **THEN** the live check `devops gh run list --workflow release.yml --limit 5` shows the later run as waiting until the earlier run ends

#### Scenario: The workflows pass their checks
- **WHEN** a person runs `uv run devops ci --check --only actionlint,zizmor`
- **THEN** both commands exit 0

## MODIFIED Requirements

### Requirement: Release workflow requests owner review and Renovate avoids per-package automerge opt-outs
The job `Release / Release Please`, which `.github/workflows/release.yml` calls from the library `github-workflows`, SHALL use the release App token in its step `Request review on the release pull request` to request `dan-petty` on open release pull requests when the author is not `dan-petty` and `dan-petty` is not already requested. `.github/renovate.json` SHALL NOT override `automerge` to `false` on package rules, so approved updates merge automatically once checks pass.

#### Scenario: Release workflow and Renovate config pass validation
- **WHEN** a person or CI runs `uv run devops ci --check --only actionlint,zizmor` and `renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** both commands exit 0

## REMOVED Requirements

### Requirement: The release workflow isolates concurrency per branch
**Reason**: The repository template renders `release.yml` with the concurrency group `release`, and only a push to `main` starts the workflow.
**Migration**: The requirement "The release runs do not overlap" holds the new group.
