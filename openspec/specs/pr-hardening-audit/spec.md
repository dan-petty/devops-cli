# pr-hardening-audit Specification

## Purpose
How the hardening audit decides that a merged defect pull request added a guardrail, and how the audit workflow shows the result after the merge without an issue and without a failed run.

## Requirements

### Requirement: A test counts as a hardening surface
`audit_pr_hardening` SHALL count an addition under `tests/` as a hardening guardrail.

#### Scenario: A defect pull request adds a regression test
- **WHEN** A defect pull request adds lines under `tests/` and adds no line under another hardening surface.
- **THEN** The audit reports the pull request as hardened and names `tests/`.

### Requirement: A living spec counts as a hardening surface
`audit_pr_hardening` SHALL count an addition under `openspec/specs/` as a hardening guardrail.

#### Scenario: A defect pull request adds a living spec requirement
- **WHEN** A defect pull request adds lines under `openspec/specs/` and adds no line under another hardening surface.
- **THEN** The audit reports the pull request as hardened and names `openspec/specs/`.

### Requirement: No guardrail leaves the pull request unhardened
`audit_pr_hardening` SHALL report a defect pull request with no addition under a hardening surface as not hardened, and SHALL count no addition under `openspec/changes/`.

#### Scenario: A defect pull request adds only product code
- **WHEN** A defect pull request adds lines under `src/` only.
- **THEN** The audit reports the pull request as not hardened and names no surface.

#### Scenario: A defect pull request adds only a change folder
- **WHEN** A defect pull request adds lines under `openspec/changes/` and under `src/`, and adds no line under another hardening surface.
- **THEN** The audit reports the pull request as not hardened and names no surface.

### Requirement: Pull request 3467 reports hardened
The audit SHALL report the recorded file list of pull request 3467 as hardened.

#### Scenario: The recorded file list of pull request 3467 is audited
- **WHEN** A test audits the file list recorded for pull request 3467.
- **THEN** The audit reports the pull request as hardened through its `tests/` and `openspec/specs/` additions.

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

### Requirement: A failed merged pull-request read raises a project error
`_fetch_merged_prs_payload` SHALL raise `GitHubUnreadError` when `gh pr list` exits non-zero, when its output is not JSON, or when the decoded answer is not a JSON list.

#### Scenario: The GitHub process exits non-zero
- **WHEN** a test answers `gh pr list` with exit 1 and error text
- **THEN** `_fetch_merged_prs_payload` raises `GitHubUnreadError` whose message holds the masked error text

#### Scenario: The answer is not JSON
- **WHEN** a test answers `gh pr list` with exit 0 and text that is not JSON
- **THEN** `_fetch_merged_prs_payload` raises `GitHubUnreadError`

#### Scenario: The answer is not a JSON list
- **WHEN** a test answers `gh pr list` with exit 0 and a JSON object that is not a list
- **THEN** `_fetch_merged_prs_payload` raises `GitHubUnreadError`

### Requirement: A failed read exits the hardening report with status 1
`devops pr hardening-report` and `devops pr hardening-report --fail-on-missing` SHALL exit 1 and print the masked GitHub error text when `_fetch_merged_prs_payload` raises `GitHubUnreadError`, and SHALL NOT print the no-defect line.

#### Scenario: The pull-request read fails
- **WHEN** a test makes `gh pr list` exit 1 with stderr that holds a token-shaped value and runs `devops pr hardening-report --fail-on-missing`
- **THEN** the command exits 1, prints the masked error text, prints no raw token value, and prints no no-defect line

#### Scenario: The answer is not a JSON list
- **WHEN** a test makes `gh pr list` exit 0 and print a JSON object and runs `devops pr hardening-report --fail-on-missing`
- **THEN** the command exits 1, prints the masked error text, and prints no no-defect line

### Requirement: An empty merged pull-request list reports no defects
`devops pr hardening-report` and `devops pr hardening-report --fail-on-missing` SHALL exit 0 and print their no-defect line when `_fetch_merged_prs_payload` returns an empty list from a valid JSON list `[]`.

#### Scenario: GitHub returns a valid empty list
- **WHEN** a test makes `gh pr list` exit 0 and print `[]`
- **THEN** both commands exit 0 and print `No merged defect pull requests found matching criteria.`
