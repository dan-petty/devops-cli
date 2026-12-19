# Tasks

## 1. Behavior

- [x] 1.1 Write the failing launcher test
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_submit.py -k fits_no_node`
- [x] 1.2 Add the check, the node read, the packaged template and the ClusterRole
  - Verification: `$ uv run pytest tests/roadmap/implement tests/invariants/test_devcontainer_config.py`

## 2. Documents

- [x] 2.1 Update docs/CLUSTER.md
  - Verification: `$ uv run devops docs check`
