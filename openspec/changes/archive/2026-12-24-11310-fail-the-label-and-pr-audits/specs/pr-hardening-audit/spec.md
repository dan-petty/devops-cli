# Spec Delta

## ADDED Requirements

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
