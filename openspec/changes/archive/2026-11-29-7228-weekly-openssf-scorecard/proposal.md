# Proposal: Run OpenSSF Scorecard each week and restrict workflow permissions

## Issue

Closes #7228.

## Why

No workflow runs the OpenSSF Scorecard on the repository, and four workflows (`ci.yml`, `codeql.yml`, `cleanup-devcontainer.yml`, and `copilot-setup-steps.yml`) omit a top-level `permissions: {}` block.

## What Changes

- Add `.github/workflows/scorecard.yml` with weekly `schedule` and `workflow_dispatch` triggers, top-level `permissions: {}`, least job permissions (`contents: read`, `security-events: write`, `id-token: write`), SHA-pinned actions (`actions/checkout`, `ossf/scorecard-action`, `github/codeql-action/upload-sarif`), `publish_results: true`, and SARIF upload to code scanning.
- Add top-level `permissions: {}` to `.github/workflows/ci.yml`, `.github/workflows/codeql.yml`, `.github/workflows/cleanup-devcontainer.yml`, and `.github/workflows/copilot-setup-steps.yml`.

## Capabilities

### New Capabilities

- `ci-openssf-scorecard`: Runs the OpenSSF Scorecard on a weekly schedule and manual dispatch, publishes results, uploads SARIF to code scanning, and enforces top-level `permissions: {}` on all listed workflows.

## Impact

- `.github/workflows/scorecard.yml`
- `.github/workflows/ci.yml`
- `.github/workflows/codeql.yml`
- `.github/workflows/cleanup-devcontainer.yml`
- `.github/workflows/copilot-setup-steps.yml`
