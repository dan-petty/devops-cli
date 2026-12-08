# Tasks

## 1. Behavior

- [x] 1.1 Add `agent` ACL user private-repository listing test in `tests/roadmap/stores/test_listing_shared.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 0 tests/roadmap/stores/test_listing_shared.py`
- [x] 1.2 Add `agent` ACL user private-repository issue cache test in `tests/roadmap/stores/test_brain_issues.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 0 tests/roadmap/stores/test_brain_issues.py`

## 2. Documents

- [x] 2.1 Validate documentation and OpenSpec change
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check && UV_COMPILE_BYTECODE=0 uv run openspec validate 6589-agent-private-repo-cache --strict`
