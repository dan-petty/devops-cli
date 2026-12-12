# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for each structure finding, the link by tag and the field `repo`
  - Verification: `$ uv run pytest tests/grafana/test_grafana_dashboards.py tests/grafana/test_service_dashboard.py`
- [x] 1.2 Add the structure check to the linter and the field `repo` to the template
  - Verification: `$ uv run pytest tests/grafana`
- [x] 1.3 Give the 7 dashboards of `k8s/devops/dashboards/` the structure
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards`

## 2. Documents

- [x] 2.1 Add the row "Dashboard folder" to `docs/DESIGN.md` and update the two specs
  - Verification: `$ uv run devops openspec validate 9524-dashboard-structure --strict`
