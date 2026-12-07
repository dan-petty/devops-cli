# Tasks

## 1. The deletion (documents)

- [x] 1.1 Delete `tests/fixtures/roadmap/plan_heads/`, its glob in `CONST_DOCS_INVENTORY` and row AW-J6, and use `worker-1` in `tests/roadmap/test_roadmap_incident.py`.
  - Verification: `$ test ! -e tests/fixtures/roadmap/plan_heads && ! git grep -n plan_heads -- ':!openspec/changes/archive'`
- [x] 1.2 Run the tests and the docs check, and validate the change artifacts.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_incident.py tests/docs -q && uv run devops docs check && uv run devops openspec validate 8951-delete-unused-plan-head-fixtures --strict`
