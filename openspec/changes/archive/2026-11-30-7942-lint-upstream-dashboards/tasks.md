# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the upstream marks
  - Verification: `$ uv run devops ci test tests/grafana/test_grafana_dashboards.py`
- [x] 1.2 Skip the design checks for an upstream copy
  - Verification: `$ uv run devops ci test tests/grafana/test_grafana_dashboards.py`

## 2. Documents

- [x] 2.1 Document the marks in `k8s/README.md`, `docs/DESIGN.md` and the command help
  - Verification: `$ uv run devops ci docs`
