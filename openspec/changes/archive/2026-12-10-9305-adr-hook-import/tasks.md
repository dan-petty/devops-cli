# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: import of the hook module, early exit, package names
  - Verification: `$ uv run pytest tests/docs/test_docs_adr_path_history.py`
- [x] 1.2 Make the package exports and the hook imports lazy
  - Verification: `$ uv run pytest tests/docs`

## 2. Documents

- [x] 2.1 Add the requirement to the spec `adr-records`
  - Verification: `$ uv run devops openspec validate --all --strict`
