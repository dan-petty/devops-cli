## MODIFIED Requirements

### Requirement: Gitleaks scans the pull request range in CI
The `Static Analysis` job MUST install gitleaks and run it on the commits of the pull request range, and MUST fail on a finding.

#### Scenario: The workflow checks pass
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs
- **THEN** the command exits 0 and reports no finding
