## MODIFIED Requirements

### Requirement: The drift check reads every Service repository
`devops repos onboard --all --plan` SHALL run the plan of each repository of `service.repos`, SHALL print each report, and SHALL exit 1 when any of them has a `pending`, `failed` or `not readable` row. With `--exit-zero`, such a row SHALL not change the exit code, and an error that stops the run SHALL still exit non-zero. The command SHALL refuse `--exit-zero` without `--all`.

#### Scenario: One repository drifts
- **WHEN** `service.repos` holds two repositories and one of them allows merge commits
- **THEN** both reports print, each request is a GET, and the command exits 1

#### Scenario: A drift with --exit-zero
- **WHEN** `--all --plan --exit-zero` runs and a repository allows merge commits
- **THEN** the drift gauge counts the row and the command exits 0

#### Scenario: --exit-zero without --all
- **WHEN** `--plan --exit-zero` runs on one repository
- **THEN** the command exits 2 and sends no request
