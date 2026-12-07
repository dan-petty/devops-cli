# gh-app-suspension Specification

## Purpose

Provide CLI commands to suspend and unsuspend configured Service GitHub App installations via App JWT authentication, and keep cluster stop-switch documentation aligned with automated execution and leaked-key fallback rules.

## Requirements

### Requirement: Service App installation suspend and unsuspend commands
`devops gh app-suspend` and `devops gh app-unsuspend` SHALL support `--owner` and `--dry-run`. Dry runs SHALL read no credentials, send no requests, and print `PUT` or `DELETE /app/installations/<id>/suspended`. Real runs SHALL call `GitHubSession.rest` with `app_jwt`, fail naming the ID on 404, and log no secrets.

#### Scenario: Dry run prints planned installation suspension requests
- **WHEN** `devops gh app-suspend --dry-run` or `devops gh app-unsuspend --dry-run` runs with `service.github_app.installation_ids` configured
- **THEN** it exits 0, reads 0 keyring secrets, makes 0 network requests, and prints one `PUT` or `DELETE /app/installations/<id>/suspended` line per matching installation

#### Scenario: Real command sends App JWT request and handles 204 and 404
- **WHEN** `devops gh app-suspend` or `devops gh app-unsuspend` executes with a valid RSA key from environment or keyring
- **THEN** it calls `GitHubSession.rest` with `PUT` or `DELETE`, `/app/installations/<id>/suspended`, and `token=partial(app_jwt, app)`, exits 0 printing owner and ID on 204, exits non-zero naming the installation ID on 404, and logs or prints neither the key nor JWT

### Requirement: Cluster stop switch documents automated suspension and leaked-key fallback
`docs/CLUSTER.md` Stop switch Step 1 SHALL instruct agents to run `devops gh app-suspend` with second-agent verification and retry limit, note `devops gh app-unsuspend` after fix verification, keep web suspension by a person when the private key leaked, and contain zero occurrences of `"Only a person can do this"`.

#### Scenario: Cluster runbook updated for app-suspend
- **WHEN** `docs/CLUSTER.md` is inspected
- **THEN** `"Only a person can do this"` appears 0 times and Stop switch Step 1 documents `devops gh app-suspend`, `devops gh app-unsuspend`, the second-agent check, the limit, and web suspension on key leak
