# Tasks

## 1. Behavior

- [x] 1.1 Update `src/devops_cli/k8s/dashboard_queries/devops-roadmap-service.yaml` and `src/devops_cli/roadmap/project_review/catalog.yaml` to query `agentgateway_requests_total{route="devops/roadmap-service"}` with label `status`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/project_review/ -k catalog`

## 2. Documents

- [x] 2.1 Update the SLO 5 row in `k8s/README.md`
  - Verification: `$ uv run devops docs check`
