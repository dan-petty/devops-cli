# Design: Verify GitHub App Webhooks with One Secret

## Context

`gidgethub` provides single-secret `X-Hub-Signature-256` verification inside `Event.from_http`, whereas `server/routes/webhooks.py` keeps custom pre-read guards (draining 503, `Content-Type` 415, missing signature 401, `Content-Length` > 25 MiB 413), streaming body cap enforcement, single constant-time `HmacSha256.verify`, managed-repository filtering, and App-event acknowledgment (`pong` / `no_subscriber`). Keeping `HmacSha256` with one App secret simplifies the route and removes per-repository secret map logic.

## Decisions

1. **Single App webhook secret without shim**:
   - Declare `Credential("service.github_app.webhook_secret", ...)` in `src/devops_cli/config/env.py` and `get_service_github_app_webhook_secret(settings)` in `src/devops_cli/config/settings.py`. Remove `service.webhook_secrets` and `get_service_webhook_secrets`.
   - Keep `DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET` optional (`required=False`) in `CLUSTER_SECRETS` (`devops/devops-cli`).
   - Require non-empty `service.github_app.webhook_secret` in `validate_service_mode` (returning `str`) for `devops serve --service`; store `webhook_secret: str` on `ServiceManager` and warn if an unconfigured secret is passed directly via `create_service_app`.
2. **Webhook authentication and routing**:
   - Verify `signature` against `service_manager.webhook_secret` with `HmacSha256.verify` before JSON validation (`401 invalid signature` on mismatch or empty secret).
   - Validate JSON into `GitHubWebhookPayload` (`repository: WebhookRepository | None = None`).
   - If `payload.repository is not None`, require `payload.repository.full_name in service_manager.managed_repos`, else return `403 unmanaged repository`.
   - If `payload.repository is None`: `_route` returns `200 pong` for `ping` and `200 no_subscriber` for App-level events (`installation`, `installation_repositories`, etc.); if a consumer ever subscribed without a repository, guard `repository`-dependent consumers cleanly.
3. **App JWT reads for onboarding and failed deliveries**:
   - Add `app_webhook_config(app)` (`GET /app/hook/config`) and `app_hook_deliveries(app, path)` (`GET /app/hook/deliveries*`) in `src/devops_cli/github/app_installation.py` using `gidgethub.httpx.GitHubAPI` + `session_client()`, returning headers (`Link`) + JSON so `hook_deliveries.py` can paginate App deliveries safely within the existing `_API_ORIGIN` guard and `DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES` cap.
   - `hook_deliveries.py` reads `GET /app/hook/deliveries?per_page=...`, stops when `delivered_at < since`, and for each non-2xx delivery in `[since, now]` reads `GET /app/hook/deliveries/{delivery_id}` to match `request.payload.repository.full_name == repo.display`.
   - `service_rows.py` row 12 (`webhook_row`) checks `_webhook_url_is_default(settings)` (`RowState.PERSON`), else reads `GET /app/hook/config` via App JWT and checks URL/content-type (`RowState.PRESENT` when matching, else `RowState.PERSON` / `RowState.NOT_READABLE`). Remove per-repo `/hooks` creates/patches, `service.webhook_secrets` writes, and `get_repository_hooks` / `RepositoryHook` if unused.
