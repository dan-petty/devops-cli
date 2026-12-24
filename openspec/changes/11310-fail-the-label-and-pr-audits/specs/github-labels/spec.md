# Spec Delta

## ADDED Requirements

### Requirement: A failed pull-request read raises a project error
`_get_repo_prs` SHALL raise `GitHubUnreadError` when `gh pr list` exits non-zero, when its output is not JSON, or when the decoded answer is not a JSON list.

#### Scenario: The GitHub process exits non-zero
- **WHEN** a test answers `gh pr list` with exit 1 and error text
- **THEN** `_get_repo_prs` raises `GitHubUnreadError` whose message holds the masked error text

#### Scenario: The answer is not JSON
- **WHEN** a test answers `gh pr list` with exit 0 and text that is not JSON
- **THEN** `_get_repo_prs` raises `GitHubUnreadError`

#### Scenario: The answer is not a JSON list
- **WHEN** a test answers `gh pr list` with exit 0 and a JSON object that is not a list
- **THEN** `_get_repo_prs` raises `GitHubUnreadError`

### Requirement: A failed read exits the label audit with status 1
`devops gh label audit` SHALL exit 1 and print the masked GitHub error text when `_get_repo_prs` raises `GitHubUnreadError`, and SHALL NOT print the compliance line.

#### Scenario: The pull-request read fails
- **WHEN** a test makes `gh pr list` exit 1 with stderr that holds a token-shaped value and runs `devops gh label audit`
- **THEN** the command exits 1, prints the masked error text, prints no raw token value, and prints no compliance line

### Requirement: An empty pull-request list passes the label audit
`devops gh label audit` SHALL exit 0 and print its compliance line when `_get_repo_prs` returns an empty list from a valid JSON list `[]`.

#### Scenario: GitHub returns a valid empty list
- **WHEN** a test makes `gh pr list` exit 0 and print `[]`
- **THEN** `devops gh label audit` exits 0 and prints `All open pull requests comply with taxonomy labeling standards!`
