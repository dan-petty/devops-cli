## 1. Remove unused repository_hooks permission and update text
- [x] 1.1 Remove `repository_hooks: read` from `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS` and `ROW_TOKEN_PERMISSIONS[ServiceRow.METRICS]`.
- [x] 1.2 Update `src/devops_cli/roadmap/run.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`, `docs/CLUSTER.md`, and ADR 0059 Status History.

## 2. Update tests and specs
- [x] 2.1 Update `tests/github/test_github_app_identity.py` and `tests/github/onboard/test_service_onboard.py`.
- [x] 2.2 Validate and archive OpenSpec deltas for `roadmap-service-alerts` and `github-app-identity`.
- [x] 2.3 Run pytest, promtool, ruff, mypy, rumdl, and docs check.
