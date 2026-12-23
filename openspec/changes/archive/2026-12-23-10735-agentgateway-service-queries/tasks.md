# Tasks

## 1. Service dashboards (behavior)

- [x] 1.1 Change the expected queries of the template and of the cases to the agentgateway series, and see the tests fail
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py tests/prometheus/test_dashboard_queries.py`
- [x] 1.2 Change the defaults of `ServiceSpec` and the cases of `devops-roadmap-service.yaml`
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py tests/prometheus/test_dashboard_queries.py`

## 2. Review facts (behavior)

- [x] 2.1 Recognize a `route` selector as a fixed namespace in the catalog test, and change `prometheus.ingress_codes`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_catalog.py`

## 3. SLO 6 (behavior)

- [x] 3.1 Add the cases of a Gateway failure and of the answers that do not count, and see the first case fail
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 3.2 Change the Sloth spec and render the rules
  - Verification: `$ uv run pre-commit run sloth-render --hook-stage manual --all-files`

## 4. Build order of the base (manifests)

- [x] 4.1 Remove the kind `Middleware` from `orderFirst`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 5. Documents

- [x] 5.1 Correct `k8s/README.md`, `docs/CLUSTER.md` and the comment of the `brain-mcp` Service
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
