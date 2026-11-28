# Tasks

## 1. Implement pipeline dashboard validation and failing tests (behavior)

- [x] 1.1 Write failing unit tests in `tests/grafana/test_grafana_dashboards.py` for declared metrics, required pipeline panels, `job`/`repo` variable filters, `last_over_time` on gauges, and emptying `deferred_metrics`.
  - Verification: `$ uv run devops ci test tests/grafana/test_grafana_dashboards.py`
- [x] 1.2 Add `src/devops_cli/grafana/pipeline_dashboard.py` (exported in `src/devops_cli/grafana/__init__.py`) and pass the unit tests in `tests/grafana/test_grafana_dashboards.py`.
  - Verification: `$ uv run devops ci test tests/grafana/test_grafana_dashboards.py`

## 2. Create and provision the roadmap pipeline dashboard (manifest)

- [x] 2.1 Create `k8s/devops/dashboards/roadmap-pipeline.json`, register it in `k8s/devops/dashboards/kustomization.yaml` and `_PURE_DEVOPS_CLI_DASHBOARDS` in `tests/telemetry/test_telemetry_instruments.py`, and add pipeline checks to `tests/gate/k8s_checks/dashboards.py`.
  - Verification: `$ uv run devops ci --check --only k8s`

## 3. Chart the deferred counters in the Roadmap Service row (manifest)

- [x] 3.1 Add the four `CONST_SERVICE_METRIC_IMPLEMENT_*` panels to the `Roadmap Service` row of `k8s/devops/dashboards/roadmap-service-telemetry.json`, remove `deferred_metrics` from `tests/grafana/test_grafana_dashboards.py`, and add fixture cases to `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`.
  - Verification: `$ uv run devops ci test tests/grafana/test_grafana_dashboards.py tests/prometheus/test_dashboard_queries.py`

## 4. Add promtool fixture cases for the pipeline dashboard (manifest)

- [x] 4.1 Create `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml` covering all five pipeline panels against sample item fixture series and verify with `tests/prometheus/test_dashboard_queries.py`.
  - Verification: `$ uv run devops ci test tests/prometheus/test_dashboard_queries.py`

## 5. Quality gates and docs (documents)

- [x] 5.1 Run docs, openspec, lint, format, typecheck, test-tree, k8s, and affected test suites.
  - Verification: `$ uv run devops ci --check --only docs,openspec,lint,format,typecheck,test-tree,k8s`

Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
