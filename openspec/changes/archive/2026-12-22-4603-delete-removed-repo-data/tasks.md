# Tasks

## 1. Behavior

- [x] 1.1 Add `absent_repo_waiting_key`, `cleanup_absent_repositories`, and `CONST_ROADMAP_ABSENT_REPOSITORIES`
  - Verification: `$ uv run pytest tests/roadmap/test_absent_repo_cleanup.py -q`
- [x] 1.2 Remove unused `off_repos` path from `brain_upkeep.py` and `brain_audit.py` while keeping repair deletion bound and TTL checks
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_brain_daily.py -q`

## 2. Documents

- [x] 2.1 Verify code formatting, typing, and tests pass
  - Verification: `$ uv run mypy --strict src/devops_cli/roadmap/sweep.py src/devops_cli/roadmap/brain_upkeep.py src/devops_cli/roadmap/brain_audit.py`
