# Design: Read-Only Roadmap Service API (#4586)

## Context

ADR 0029 places a cluster-private, read-only HTTP API at `/api/v1/roadmap/` inside the roadmap Service (`create_service_app`), reading exclusively from `valkey-roadmap` (`#4582` item read model and `#4563` shared state keys) with one named read-only bearer token per reader (`grafana`, `startpage`, `cli`).

## Decisions

1. **Single `ValkeyReader` seam**: All six data routes depend solely on `RoadmapReader` (`ValkeyReader` in production, replaced by a fake in tests). Any Valkey read error produces HTTP 503 on data routes and `status: "down"` on `/api/v1/roadmap/health`.
2. **Named bearer tokens with constant-time SHA-256 comparison**: `service.api.tokens` parses JSON from `DEVOPS_CLI_SERVICE_API_TOKENS`. Requests hash the presented bearer token with SHA-256 and compare against every stored SHA-256 digest via `hmac.compare_digest` without short-circuiting. Valid requests set span attribute `token.name` and never log token values.
3. **Derived cluster secret in `devops/devops-cli` only**: Three generated `urlsafe(32)` input keys (`roadmap_api_token_grafana`, `roadmap_api_token_startpage`, `roadmap_api_token_cli`) feed `DerivedSource` key `DEVOPS_CLI_SERVICE_API_TOKENS`. No other namespace Secret is written here.
4. **OpenAPI snapshot without CDN docs**: `FastAPI(openapi_url="/api/v1/roadmap/openapi.json", docs_url=None, redoc_url=None)` excludes webhooks and probes (`include_in_schema=False`) and keeps `/docs` and `/redoc` at 404. `tests/server/test_roadmap_api.py` enforces exact equality with `docs/roadmap/service-api.openapi.json`.
5. **Cluster-private NetworkPolicy**: `roadmap-service-ingress` admits TCP 8000 only from `monitoring` pods labeled `app.kubernetes.io/name: grafana` and from namespace `startpage`. Ingress `devops/roadmap-service` remains `/webhooks/github` only.
