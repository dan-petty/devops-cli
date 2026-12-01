# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the setting and of the selection
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_selection.py`
- [x] 1.2 Add the setting and read it in the implement job
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_selection.py`

## 2. Configuration and documents

- [x] 2.1 Name the two types in the Service config, copy it to the sandbox ConfigMap and update the documents
  - Verification: `$ uv run devops ci --check --only k8s,docs`
