# Change #4417: Verify GitHub App Webhooks with One Secret

## Why

The Service runs as GitHub App `devops-cli-service`, yet webhook authentication, delivery monitoring, and repository onboarding still expect a per-repository secret map (`service.webhook_secrets`) and per-repository webhooks (`/repos/<owner>/<name>/hooks`). That forces extra HMAC checks per request, rejects repository-less App events (`ping`, `installation`, `installation_repositories`) with HTTP 400, and adds per-repository hook rotation to `devops repos onboard`.

## What Changes

- **Secret configuration and cluster manifests**: Replace `service.webhook_secrets` (`DEVOPS_CLI_SERVICE_WEBHOOK_SECRETS`) with `service.github_app.webhook_secret` (`DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET`, optional in `devops/devops-cli`) across `config/env.py`, `config/settings.py`, `k8s/cluster_secrets.py`, `k8s/devops/roadmap-service/deployment.yaml`, `docs/ENV_VARS.md`, `docs/CLUSTER.md`, and `k8s/README.md`, with no backward-compatibility shim.
- **Single-secret webhook route and optional repository model**: Update `HmacSha256` usage and `_authenticated_payload` in `server/routes/webhooks.py` plus `ServiceManager` / `validate_service_mode` in `server/service.py` to check one constant-time HMAC-SHA256 digest before payload parsing, make `GitHubWebhookPayload.repository` optional in `models/webhooks.py`, acknowledge repository-less App deliveries (`pong` for `ping`, `no_subscriber` for unsubscribed App events), and refuse repository events outside `service_manager.managed_repos` with HTTP 403.
- **Onboarding row 12 and App delivery monitoring**: Update `github/onboard/service_rows.py` (row 12) and `github/onboard/routes.py` to check `GET /app/hook/config` with the App JWT instead of creating/patching `/repos/{repo}/hooks` or writing `service.webhook_secrets`. Update `github/hook_deliveries.py` to read App webhook deliveries via `GET /app/hook/deliveries` and `GET /app/hook/deliveries/{delivery_id}` with the App JWT.

## Impact

- `roadmap-service-webhooks`
- `repos-onboard`
- `roadmap-service-deployment`

## Existing Tool Considered

Reuses the existing `HmacSha256` verifier (`server/routes/webhooks.py`), `gidgethub.apps.get_jwt` / `gidgethub.sansio.decipher_response` (`github/app_installation.py`), `session_client()`, and the Service keyring/environment credential plumbing (`config/env.py`, `k8s/cluster_secrets.py`). No new external dependencies are introduced.

## Feasibility

Verified feasible directly against FastAPI webhook routing, `gidgethub` App JWT helpers, the Kustomize secret spec, and `devops repos onboard` row checks; no external infrastructure change is needed beyond post-merge cluster secret provisioning.
