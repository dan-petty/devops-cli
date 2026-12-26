# Tasks

## 1. The code and its tests

Kind: refactor. Changes: `src/devops_cli/roadmap/run.py`, `src/devops_cli/server/service.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/telemetry/instruments.py`, `tests/`.

- [x] 1.1 Delete the file form of the failure ledger and the gauge.
  - Verification: `$ git grep -n -e 'CONST_SERVICE_FAILURES_FILENAME' -e 'keep_state_record' -e 'prime_state_gauges' -e 'StateRecord' -e 'CONST_SERVICE_METRIC_STATE_UNKEPT' -- src/ tests/` finds no match.
- [x] 1.2 Move the tests of the ledger rules to the fake store, and test a write that the store does not answer.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_run_failure_ledger.py tests/roadmap/test_roadmap_ledger_retry_after.py tests/github/test_service_limits.py`

## 2. The alert and the dashboard

Kind: config. Changes: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/devops/dashboards/roadmap-service-telemetry.json`, `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`.

- [x] 2.1 Delete the alert `RoadmapServiceStateUnkept`, its promtool cases and the panel of the gauge.
  - Verification: `$ uv run pytest tests/prometheus tests/grafana`

## 3. The documents and the specs

Kind: docs. Changes: `docs/CLUSTER.md`, `docs/TELEMETRY.md`, `k8s/README.md`, `openspec/`.

- [x] 3.1 Delete the texts of the gauge and the alert.
  - Verification: `$ git grep -n -e 'RoadmapServiceStateUnkept' -e 'devops_cli_service_state_unkept' -- src/ k8s/ docs/ openspec/specs/` finds no match.
- [x] 3.2 Change the requirements that name the file.
  - Verification: `$ uv run devops openspec validate --all --strict`
