## ADDED Requirements

### Requirement: Per-row token permission table
`src/devops_cli/github/app_installation.py` SHALL define `ROW_TOKEN_PERMISSIONS` covering every `ServiceRow`, with `ServiceRow.STAGE` granting `contents`, `pull_requests`, and `issues` at `write`.

#### Scenario: Table covers each row
- **WHEN** `uv run pytest tests/github/test_job_token_permissions.py` inspects `ROW_TOKEN_PERMISSIONS`
- **THEN** every `ServiceRow` member has an entry and `ServiceRow.STAGE` grants `contents`, `pull_requests`, and `issues` at `write`

### Requirement: Scoped installation token
`mint_row_installation_token` SHALL mint an installation access token carrying `ROW_TOKEN_PERMISSIONS[row]` and `repositories` limited to the job repository.

#### Scenario: Stage mint uses its row
- **WHEN** `mint_row_installation_token` runs for `ServiceRow.STAGE` against the fake GitHub API
- **THEN** `POST /app/installations/{id}/access_tokens` carries the `stage` permissions and only the target repository

### Requirement: Missing permission row
`row_token_permissions` and `mint_row_installation_token` MUST raise `ConfigurationError` naming the unknown row and send zero requests when a row has no permission entry.

#### Scenario: Unknown row stops
- **WHEN** `mint_row_installation_token` is called with an unknown row string
- **THEN** it raises `ConfigurationError` naming that row and sends zero token requests

### Requirement: Required row parameter
`mint_row_installation_token` MUST require the `ServiceRow` argument so omitting it raises `TypeError` with zero requests sent.

#### Scenario: Omitted row raises TypeError
- **WHEN** `mint_row_installation_token` is called without a `row` argument
- **THEN** Python raises `TypeError` and the fake GitHub records zero requests
