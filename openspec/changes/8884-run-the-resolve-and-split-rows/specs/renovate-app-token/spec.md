# Spec Delta

## ADDED Requirements

### Requirement: The Service App choice asks for exactly the read permissions
`devops gh app-token --app service --write <path>` SHALL read `service.github_app.app_id`, `service.github_app.slug`, `service.github_app.installation_ids` (one owner) and `service.github_app.private_key`, and SHALL send one `POST /app/installations/<id>/access_tokens` whose body names exactly `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`. `--dry-run` SHALL send no request and read no key.

#### Scenario: A dry run of the Service choice
- **WHEN** `devops gh app-token --app service --write <path> --dry-run` runs with `service.github_app` set and a GitHub fake
- **THEN** the command exits 0, its output holds the request and the read permissions only, the GitHub fake records no request, and `<path>` does not exist

#### Scenario: The drift setting does not widen the Service token
- **WHEN** the command runs with the Service App choice and `service.github_app.drift_check` is true
- **THEN** the request body names only the permissions of `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`

#### Scenario: Several owners with none in scope
- **WHEN** the command runs with the Service App choice and two owners in `service.github_app.installation_ids`
- **THEN** it exits 1 with the error that names the owners and sends no request

#### Scenario: A minted Service token asks for the read set
- **WHEN** the command runs with the Service App choice and GitHub answers with a token
- **THEN** it sends one request whose body names only the permissions of `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` and writes the token to `<path>` with mode 0600
