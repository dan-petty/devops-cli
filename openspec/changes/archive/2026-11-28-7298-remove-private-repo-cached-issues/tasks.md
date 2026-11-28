# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for private-repo cached issue removal, `SWEEP_USER` preservation, and soft failure / budget bounds
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/stores/test_brain_issues.py`
- [x] 1.2 Implement bounded `SCAN` + `UNLINK` private-repo issue eviction in `brain_issues.py` and `visibility.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/stores/test_brain_issues.py tests/roadmap/stores/test_github_store_brain.py`

## 2. Documents

- [x] 2.1 Validate `project-brain/shared-cache` OpenSpec delta
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops openspec check`
