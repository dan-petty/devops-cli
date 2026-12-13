## ADDED Requirements

### Requirement: The docs-audit run asks for the docs-audit row permissions
`run_docs_audit` SHALL mint its GitHub App tokens in the phase scope of `row_token_permissions(ServiceRow.DOCS_AUDIT)` after its mode and dry-run checks, so the one-process run and its clone ask for the row set in place of the roadmap jobs' set.

#### Scenario: A one-process run as the App asks for the row set
- **WHEN** a process that acts as the App runs `run_docs_audit` for `example-org/app` in mode `on` with `confirm=True`, a clone folder that holds no Markdown page, and a GitHub fake that records each token request
- **THEN** the mint asks for exactly `actions: read`, `checks: read`, `contents: read`, `issues: write`, `metadata: read` and `pull_requests: read`, and the run reconciles its finding plan

### Requirement: The docs-audit publish phase asks for the docs-audit row permissions
`publish_docs_audit` SHALL mint its GitHub App tokens in the phase scope of `row_token_permissions(ServiceRow.DOCS_AUDIT)` after its mode check, so the `publish` container of a push Job holds no write permission for `contents`, `pull_requests` or `workflows`.

#### Scenario: A publish phase as the App asks for the row set
- **WHEN** a process that acts as the App runs `publish_docs_audit` in mode `plan` on a run folder whose `out/groups.json` holds one docs-audit group of `example-org/app`
- **THEN** the mint asks for exactly `actions: read`, `checks: read`, `contents: read`, `issues: write`, `metadata: read` and `pull_requests: read`, and the phase plans its finding issue

### Requirement: The docs-audit prepare phase asks for the prepare permissions
`prepare_docs_audit` SHALL mint its GitHub App tokens in the phase scope of `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS` after its mode check, as the `prepare` phase of the other runner Jobs does. The phase clones and writes no finding issue.

#### Scenario: A prepare phase as the App asks for the prepare set
- **WHEN** a test runs `prepare_docs_audit` in mode `plan` with the process call of the clone replaced by a recorder that answers a successful `git clone` and records `active_token_permissions()`
- **THEN** the recorded mapping is exactly `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS`: `actions`, `checks`, `contents` and `pull_requests` read, and `issues` write

### Requirement: The docs-audit row set holds each permission that the step uses
`ROW_TOKEN_PERMISSIONS[ServiceRow.DOCS_AUDIT]` SHALL hold `contents: read` for the clone, `issues: write` for the finding issues and `pull_requests: read` for the intake duplicate check, and SHALL hold no write permission for `contents`, `pull_requests` or `workflows`.

#### Scenario: The row set of the docs-audit step
- **WHEN** a test in `tests/github/test_job_token_permissions.py` reads `ROW_TOKEN_PERMISSIONS[ServiceRow.DOCS_AUDIT]`
- **THEN** the mapping is exactly `actions: read`, `checks: read`, `contents: read`, `issues: write`, `metadata: read` and `pull_requests: read`

### Requirement: A docs-audit run in mode off or a dry run mints no token
`run_docs_audit` SHALL return before it enters the token scope when its mode is `off` or its `dry_run` flag is true, so a skipped run and a dry run mint no GitHub App token.

#### Scenario: Mode off and a dry run mint nothing
- **WHEN** a process that acts as the App runs `run_docs_audit` for `example-org/app` in mode `off`, and again with `dry_run=True` in mode `plan`
- **THEN** the GitHub fake records no request to `POST /app/installations/42/access_tokens` for either run

### Requirement: ADR 0059 records the token set of the docs-audit step
The `Status History` of ADR 0059 SHALL hold one dated line that names the token sets of the docs-audit step, because the body of the record states each token set in force.

#### Scenario: The ADR check passes and the line names the sets
- **WHEN** `uv run pytest tests/invariants/test_adr_records.py -q` runs, and `git grep -n 'Fact out of date: the docs-audit step mints only' docs/adr/0059-github-app-token-sets-and-write-guards.md` runs
- **THEN** the test passes, and `git grep` prints the new dated line

### Requirement: The routine task page names the token set of the docs-audit step
`docs/ROUTINE_TASKS.md` SHALL name `row_token_permissions(ServiceRow.DOCS_AUDIT)` and `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS` as the token sets of the docs-audit step, beside the set of the pages-health step that it names.

#### Scenario: The routine page names the docs-audit token set
- **WHEN** `git grep -n -e 'row_token_permissions(ServiceRow.DOCS_AUDIT)' -e 'CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS' docs/ROUTINE_TASKS.md` runs
- **THEN** the command prints the line that names both token sets of the step
