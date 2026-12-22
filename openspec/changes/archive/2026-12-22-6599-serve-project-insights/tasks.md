# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/server/test_roadmap_api_insights.py`
  - Verification: `pytest -n 0 tests/server/test_roadmap_api_insights.py -q` failed with `ImportError` before implementation
- [x] 1.2 Add public insights projection helper in `src/devops_cli/roadmap/brain_weekly.py`
  - Verification: `pytest -n 0 tests/server/test_roadmap_api_insights.py tests/roadmap/test_brain_weekly.py -q`
- [x] 1.3 Add `InsightSummary`, `ValkeyReader.list_insights`, and `GET /api/v1/roadmap/repos/{owner}/{name}/insights`
  - Verification: `pytest -n 0 tests/server/test_roadmap_api.py tests/server/test_roadmap_api_insights.py -q`
- [x] 1.4 Regenerate `docs/roadmap/service-api.openapi.json`
  - Verification: OpenAPI snapshot test in `tests/server/test_roadmap_api.py` passes

## 2. Dashboard and Checks

- [x] 2.1 Add collapsed `Project brain` row, `loki_datasource`, and `insight_repo` to `k8s/devops/dashboards/roadmap-pipeline.json`
  - Verification: `devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json` reports 0 errors
- [x] 2.2 Validate, archive OpenSpec change, push, and open draft PR
  - Verification: `devops openspec archive 6599-serve-project-insights --yes`
