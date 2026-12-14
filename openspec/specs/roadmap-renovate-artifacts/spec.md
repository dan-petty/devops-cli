# roadmap-renovate-artifacts Specification

## Purpose

Automated detection and roadmap intake of open Renovate pull requests whose `renovate/artifacts` check fails on `uv.lock` conflicts (#8847).

## Requirements

### Requirement: Select bot pull requests with a failed uv.lock check
`devops roadmap renovate-artifacts` SHALL select only open pull requests authored by `dan-petty-renovate[bot]` whose `renovate/artifacts` check run failed and whose output names `uv.lock`, extracting the conflicting package pair, requested versions, and lock error text (#8847).

#### Scenario: Failing and passing bot pull requests
- **WHEN** open pull requests include one failing `uv.lock` Renovate pull request and one passing pull request
- **THEN** only the failing pull request is selected and its conflicting packages, versions, and error line are extracted

### Requirement: Reuse open issues, file via intake, and stay idempotent
`devops roadmap renovate-artifacts` SHALL skip pull requests carrying `<!-- devops-roadmap-renovate-artifacts -->`, SHALL link an existing open issue mentioning both conflicting packages instead of filing a duplicate, SHALL file one `fix(deps)` candidate via roadmap intake when none exists, and SHALL send no write under `--dry-run` (#8847).

#### Scenario: Second run and dry-run make no writes
- **WHEN** the command runs with `--dry-run` or runs again on a pull request carrying the hidden marker
- **THEN** no candidate is filed and no second comment is posted
