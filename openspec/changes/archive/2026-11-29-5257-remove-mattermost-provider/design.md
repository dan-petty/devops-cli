# Design

## Decisions
- **Keep alerts and deploys bootstrap in `mattermost_bootstrap.py`**: Alertmanager and Argo CD notifications still send to Mattermost webhooks, so `_ensure_team`, `_ensure_channels`, `_ensure_webhooks`, and `monitoring/alertmanager-mattermost` + `argocd/argocd-notifications-secret` pushes remain intact while `_ensure_slash_command`, `mattermost.command_token`, and pushing `devops/devops-cli` are removed.
- **Remove dead `AuthorizationToken` and `responder` dispatch**: `mattermost_roadmap_responder` was the sole user of `WebhookProvider.responder` and `AuthorizationToken` in `src/devops_cli/server/routes/webhooks.py`. Removing both avoids unexercised branches in router code; future providers can add verifiers if needed.
- **Record Status History in ADR 0009 and ADR 0021 without editing bodies**: Append one dated `Fact out of date:` Status History line to each record preserving both `body-hash` values (`tests/invariants/test_adr_records.py`).
- **Proof of graceful startup with stale env var**: `tests/server/test_mattermost_removed.py` sets `DEVOPS_CLI_MATTERMOST_COMMAND_TOKEN`, instantiates `create_service_app()`, asserts no `/webhooks/mattermost` route exists (`404`), and checks `CREDENTIALS` / `CLUSTER_SECRETS` omit `mattermost.command_token` and `DEVOPS_CLI_MATTERMOST_COMMAND_TOKEN`.

## Rejected alternatives
- **Delete all of `mattermost_bootstrap.py`**: Rejected because Alertmanager and Argo CD incoming webhooks remain active and tested under `mattermost-bootstrap`.
- **Hand-delete `openspec/specs/mattermost-roadmap-slash-command/`**: Rejected because `uv run devops openspec archive` is the sole writer of `openspec/specs/`.
- **Edit ADR bodies directly or leave Status History unchanged**: Rejected because ADR invariant checks fail on body-hash drift and ADR 0021:316 would keep naming `#4575`.
