# Tasks

## 1. Behavior

- [x] 1.1 Remove `_is_session_terminated`, `_reopen_session`, `_call_with_session_retry`, and unused `logging`/`logger` from `src/devops_cli/roadmap/mcp.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_mcp*.py`
- [x] 1.2 Remove `tests/roadmap/test_roadmap_mcp_session_retry.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_mcp*.py`

## 2. Documents

- [x] 2.1 Remove the lost-session requirement from `openspec/specs/roadmap-mcp-client/spec.md` and confirm `k8s/README.md` has no `roadmap.stage.mcp` reference
  - Verification: `$ uv run devops docs check`
