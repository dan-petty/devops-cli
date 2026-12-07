# Design

## Decisions
- Construct `GitHubSession` with the target installation's `GitHubIdentity` directly so execution succeeds when `service.github_app.private_key` lives only in the workstation keyring (without requiring `GH_TOKEN`) and when `service.github_app.installation_ids` holds multiple owners.
- Support optional `--owner` filtering; when omitted, suspend or unsuspend each configured owner in `sorted(service.github_app.installation_ids)`.
- Use `configured_app(owner=...)` in `--dry-run` planning so keyring credentials are never read and `PlannedRequest` lists `PUT` or `DELETE /app/installations/<id>/suspended`.
- Catch `GitHubNotFoundError` and re-raise with owner, installation ID, and HTTP 404 context, keeping all private keys and JWTs out of stdout, stderr, errors, and logs.

## Rejected alternatives
- Calling `devops gh api` directly with a user-supplied Bearer JWT (exposes the JWT in process arguments and shell history).
- Leaving web suspension as the only path (conflicts with Owner decision that agents execute steps a command can run).
