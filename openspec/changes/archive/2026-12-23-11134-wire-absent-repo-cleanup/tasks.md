# Tasks

## 1. Behavior

- [x] 1.1 Grant `sweep` access to `~roadmap:v1:absent:*` and re-record `recorded_acl_exchanges.json` against `valkey/valkey:9.2.2-alpine`
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/valkey/test_roadmap_state_acl_contract.py`
- [x] 1.2 Add `brain_client` support to `cleanup_absent_repositories` and wire it in `sweep_cmd` for full sweeps only
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/roadmap/test_absent_repo_cleanup.py`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md` sweep ACL table and archive OpenSpec change
  - Verification: `$ uv run devops openspec archive 11134-wire-absent-repo-cleanup`
