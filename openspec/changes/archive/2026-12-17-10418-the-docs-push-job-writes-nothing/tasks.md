# Tasks

## 1. Behavior

- [x] 1.1 Change the tests of the push unit to expect no `--confirm`, and see them fail
  - Verification: `$ uv run pytest tests/server/test_server_docs_audit_push.py -q`
- [x] 1.2 Remove `--confirm` from the args of `docs_audit_unit`
  - Verification: `$ uv run pytest tests/server/test_server_docs_audit_push.py tests/roadmap/steps/test_roadmap_step_docs_audit.py -q`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md`, `docs/ROUTINE_TASKS.md` and the `docs-audit-schedule` specification
  - Verification: `$ uv run devops openspec archive 10418-the-docs-push-job-writes-nothing`
