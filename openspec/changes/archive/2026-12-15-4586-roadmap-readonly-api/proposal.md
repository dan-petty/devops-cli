# Serve a Read-Only Roadmap API with OpenAPI (#4586)

## Why

The pipeline dashboard (Grafana Infinity), the cluster start page health tile, and the CLI need to read roadmap Service state from `valkey-roadmap`. Previously, the roadmap Service exposed no read API and kept OpenAPI disabled.

## What Changes

- Add `ValkeyReader` (`src/devops_cli/server/roadmap_reader.py`) as the sole read seam over `valkey-roadmap` via `roadmap_state_tier()`.
- Serve the cluster-private read-only `/api/v1/roadmap/*` routes (`health`, `repos`, `repos/{owner}/{name}/items`, `repos/{owner}/{name}/items/{number}`, `claims`, `budgets`, and `openapi.json`) in `src/devops_cli/server/routes/roadmap_api.py` and wire them into `create_service_app()` with webhooks and probes excluded from OpenAPI and Swagger UI/ReDoc disabled.
- Add `service.api.tokens` (`DEVOPS_CLI_SERVICE_API_TOKENS`) with constant-time SHA-256 `hmac.compare_digest` bearer auth, `token.name` span attribute, and token-free logging.
- Declare `ROADMAP_API_TOKEN_GRAFANA`, `ROADMAP_API_TOKEN_STARTPAGE`, `ROADMAP_API_TOKEN_CLI`, and derived `DEVOPS_CLI_SERVICE_API_TOKENS` in `devops/devops-cli` (`src/devops_cli/k8s/cluster_secrets.py`).
- Mount `DEVOPS_CLI_SERVICE_API_TOKENS` as an optional `secretKeyRef` in `k8s/devops/roadmap-service/deployment.yaml`, add Grafana and `startpage` TCP 8000 ingress rules to `k8s/devops/roadmap-service/networkpolicy.yaml`, commit `docs/roadmap/service-api.openapi.json`, and document `service.api.tokens` in `README.md`, `k8s/README.md`, and `k8s/devops/configmap.yaml`.

## Capabilities

### New Capabilities
- `roadmap-read-api`

## Impact

- Code: `src/devops_cli/server/roadmap_reader.py`, `src/devops_cli/server/routes/roadmap_api.py`, `src/devops_cli/server/service.py`, `src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/k8s/cluster_secrets.py`.
- Manifests & Docs: `k8s/devops/roadmap-service/{deployment,networkpolicy}.yaml`, `k8s/devops/configmap.yaml`, `docs/roadmap/service-api.openapi.json`, `README.md`, `k8s/README.md`.
