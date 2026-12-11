## MODIFIED Requirements

### Requirement: Required pull request checks never skip
The four checks required by the `main` ruleset (`Static Analysis`, `OpenSpec`, `Tests & Coverage`, and `Semantic PR title`) SHALL trigger on `pull_request` for `main` without any `if` condition that skips pull requests or `release-please--*` branches.

#### Scenario: Required jobs run on every pull request
- **WHEN** `tests/invariants/test_workflow_contracts.py` inspects `.github/workflows/ci.yml` and `.github/workflows/pr-checks.yml`
- **THEN** `Static Analysis`, `OpenSpec`, `Tests & Coverage`, and `Semantic PR title` each exist and cannot skip on `pull_request`
