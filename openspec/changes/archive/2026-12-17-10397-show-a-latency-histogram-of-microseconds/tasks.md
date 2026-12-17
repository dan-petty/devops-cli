# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests first. A spec with `latency_unit` `ms` or `us` divides each quantile and keeps the unit `s`.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py` (fails before 1.2)
- [x] 1.2 Implement the behavior.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py`

## 2. Documents

- [x] 2.1 Name the field in the row Service dashboard of `docs/DESIGN.md`.
  - Verification: `$ uv run devops docs check`
