# ci-openssf-scorecard Specification

## Purpose

Runs weekly and manual OpenSSF Scorecard checks, uploads SARIF results to code scanning, and enforces minimal top-level workflow permissions.

## Requirements

### Requirement: Weekly Scorecard workflow
The repository SHALL run the OpenSSF Scorecard each week from a workflow that a person can also start by hand, and the workflow SHALL upload its SARIF result to code scanning.

#### Scenario: The Scorecard workflow passes the workflow checks
- **WHEN** `.github/workflows/scorecard.yml` defines a weekly `schedule` and `workflow_dispatch` and `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs
- **THEN** the command exits 0 and reports no `actionlint` or `zizmor` finding on `.github/workflows/scorecard.yml`

### Requirement: Actions pinned by SHA
The Scorecard workflow MUST pin `ossf/scorecard-action` and each other action to a full commit SHA.

#### Scenario: No unpinned use in the Scorecard workflow
- **WHEN** `uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the change
- **THEN** the command exits 0 and reports no `unpinned-uses` finding on `.github/workflows/scorecard.yml`

### Requirement: Least permissions in the Scorecard workflow
The Scorecard workflow MUST declare `permissions: {}` at the top and grant only `contents: read`, `security-events: write` and `id-token: write` on the scan job.

#### Scenario: No excessive permission in the Scorecard workflow
- **WHEN** `uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the change
- **THEN** the command exits 0 and reports no `excessive-permissions` finding on `.github/workflows/scorecard.yml`

### Requirement: Top-level permissions on the three workflows
Each of `ci.yml`, `cleanup-devcontainer.yml` and `copilot-setup-steps.yml` MUST declare `permissions: {}` at the top level, so a new job gets no token scope.

#### Scenario: No default write scope in the three workflows
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the change
- **THEN** the command exits 0 and reports no `actionlint` or `zizmor` finding on the three files

### Requirement: Published Scorecard results
The Scorecard workflow SHALL publish its results to the Scorecard API, and a publication that the API refuses MUST fail the run. A refused publication MUST NOT stop the upload of the SARIF result to code scanning. The workflow MUST set no `env` and no `defaults` at the top level or on the scan job.

#### Scenario: The API accepts the publication
- **WHEN** a person or an agent starts `scorecard.yml` by hand on `main`
- **THEN** the run ends green, and its log shows `Publication enabled: true` and holds no `Unable to POST scorecard results to webapp`
