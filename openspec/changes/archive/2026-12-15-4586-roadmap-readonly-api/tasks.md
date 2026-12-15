# Tasks: #4586 Serve Read-Only Roadmap API

- [x] Write failing-first tests in `tests/server/test_roadmap_api.py` and `tests/k8s/test_roadmap_api_tokens.py`.
- [x] Add `service.api.tokens` (`DEVOPS_CLI_SERVICE_API_TOKENS`) in `src/devops_cli/config/settings.py`.
- [x] Implement `ValkeyReader` (`src/devops_cli/server/roadmap_reader.py`) and `/api/v1/roadmap/*` router (`src/devops_cli/server/routes/roadmap_api.py`).
- [x] Wire router and OpenAPI URL into `create_service_app()` with webhooks/probes excluded and Swagger UI/ReDoc off; commit `docs/roadmap/service-api.openapi.json`.
- [x] Declare the 3 generated token inputs and derived `DEVOPS_CLI_SERVICE_API_TOKENS` in `src/devops_cli/k8s/cluster_secrets.py`, update `deployment.yaml`, `networkpolicy.yaml`, `configmap.yaml`, `README.md`, and `k8s/README.md`.
- [x] Run `devops k8s push-secrets --only devops/devops-cli --plan`, push, confirm `unchanged`, and complete second-agent pod verification before merge.
