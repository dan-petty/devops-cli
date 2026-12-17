# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests of the pod pattern
  - Verification: `$ uv run pytest tests/grafana/test_service_dashboard.py -k pod_pattern`
- [x] 1.2 Add the field `pods` and use it in each pod query
  - Verification: `$ uv run pytest tests/grafana/test_service_dashboard.py`

## 2. Documents

- [x] 2.1 Say in docs/DESIGN.md what `pods` does
  - Verification: `$ uv run devops docs check`
