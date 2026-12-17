# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests first. A table with a product path loads from a folder of a repository that holds no such file, and a path that no folder holds is refused.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py tests/invariants/test_devcontainer_config.py` (fails before 1.2)
- [x] 1.2 Implement the behavior.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py tests/invariants/test_devcontainer_config.py`

## 2. Documents

- [x] 2.1 Say in `k8s/README.md` which release gives the Sloth spec of a table.
  - Verification: `$ uv run devops docs check`
