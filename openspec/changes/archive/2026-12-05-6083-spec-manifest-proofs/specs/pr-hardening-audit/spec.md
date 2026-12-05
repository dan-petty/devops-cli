## MODIFIED Requirements

### Requirement: The job summary shows the report
The audit workflow SHALL append the hardening report to `$GITHUB_STEP_SUMMARY`.

#### Scenario: The workflow file is read for the report step
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual && uv run pre-commit run zizmor --all-files --hook-stage manual` validates `.github/workflows/defect-pr-hardening-audit.yml`
- **THEN** the step running `devops pr hardening-report` writes output to `$GITHUB_STEP_SUMMARY` cleanly

### Requirement: The workflow files no issue
The audit workflow MUST NOT create an issue and MUST NOT pass `--fail-on-missing` to the report.

#### Scenario: The workflow file is read for an issue step
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual && uv run pre-commit run zizmor --all-files --hook-stage manual` validates `.github/workflows/defect-pr-hardening-audit.yml`
- **THEN** the workflow validates with no `issues create` step and no `--fail-on-missing` flag

### Requirement: The workflow holds no issue write permission
The audit workflow MUST NOT request the `issues: write` permission.

#### Scenario: The permissions block is read
- **WHEN** `uv run pre-commit run zizmor --all-files --hook-stage manual && uv run pre-commit run actionlint --all-files --hook-stage manual` validates `.github/workflows/defect-pr-hardening-audit.yml`
- **THEN** the `permissions` block grants `contents: read` and `pull-requests: read` only, with no `issues` entry

## REMOVED Requirements

### Requirement: The workflow cites the owning document
**Reason**: The requirement only restated a static documentation citation inside `.github/workflows/defect-pr-hardening-audit.yml` with no workflow behavior or lint rule (#6083).
**Migration**: None. `docs/SELF_IMPROVEMENT.md` documents the PR hardening audit directly.
