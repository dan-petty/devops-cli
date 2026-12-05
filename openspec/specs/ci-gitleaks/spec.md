# ci-gitleaks Specification

## Purpose

Scans staged commits and pull request ranges with gitleaks to block secret leaks before commit and merge while allowlisting test fixtures.

## Requirements

### Requirement: Gitleaks hook on commit
The repository MUST run the gitleaks scanner at the pre-commit stage of each commit.

#### Scenario: A staged test token stops the commit
- **WHEN** a file holding a synthetic secret outside allowlisted paths is staged and `gitleaks git --pre-commit --redact --staged --verbose --config .gitleaks.toml` runs
- **THEN** the command exits 1 and prints the gitleaks rule ID of the match

### Requirement: Gitleaks configuration accepts the test fixtures
The repository SHALL hold a `.gitleaks.toml` that extends the default rules and allowlists the paths of the test fixtures.

#### Scenario: A staged fake GitHub token in a test passes the hook
- **WHEN** a line holding a synthetic GitHub token is staged in `tests/security/test_security_gitleaks.py` and the hook runs with `--config .gitleaks.toml`
- **THEN** the hook exits 0 and reports `no leaks found`

### Requirement: Gitleaks scans the pull request range in CI
The `Static Analysis` job MUST install gitleaks and run it on the commits of the pull request range, and MUST fail on a finding.

#### Scenario: The workflow checks pass
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs
- **THEN** the command exits 0 and reports no finding
