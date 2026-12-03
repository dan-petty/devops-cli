# Tasks

## 1. Documents

- [x] 1.1 Give each project step, cleanup, unexposed rotation, setting and node step of `docs/` and `k8s/README.md` to an agent, with the review of `SECURITY.md#agent-steps`
  - Verification: `$ uv run devops docs generate --check`
- [x] 1.2 Add a Status History line to ADR 0013, 0026, 0035, 0038, 0041 and 0046
  - Verification: `$ uv run devops ci test tests/invariants/test_adr_records.py`
