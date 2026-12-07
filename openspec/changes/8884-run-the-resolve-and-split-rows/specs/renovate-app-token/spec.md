# Spec Delta

## ADDED Requirements

### Requirement: The Service App choice asks for exactly the read permissions
`devops gh app-token --app service --write <path>` SHALL read `service.github_app.app_id`, `service.github_app.installation_ids` and `service.github_app.private_key`, and SHALL send one `POST /app/installations/<id>/access_tokens` whose body names exactly `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`. `--dry-run` SHALL send no request and read no key.

#### Scenario: A dry run of the Service choice
- **WHEN** `devops gh app-token --app service --write <path> --dry-run` runs with `service.github_app` set and a GitHub fake
- **THEN** the command exits 0, its output holds the request and the read permissions only, the GitHub fake records no request, and `<path>` does not exist

#### Scenario: A minted Service token asks for the read set
- **WHEN** the command runs with the Service App choice and GitHub answers with a token
- **THEN** it sends one request whose body names only the permissions of `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` and writes the token to `<path>` with mode 0600
