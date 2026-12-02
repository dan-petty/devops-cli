# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for moved-head checkout skip, omitted result line with incremented skipped counter, and watch-row pull request head re-read before Job start
  - Verification: `$ UV_COMPILE_BYTECODE=0 GIT_EDITOR=true uv run --no-sync pytest tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_row.py -q`
- [x] 1.2 Return `skipped` (`Head has moved`) with exit 0 when `open_checkout` sees a moved remote head tip
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run --no-sync devops ci test tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py`
- [x] 1.3 Omit `roadmap job result:` line and increment `devops_cli_service_fix_checks_jobs_total` (`result="skipped"`) on moved-head skips, and re-read pull request head before creating a fix-checks Job
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run --no-sync devops ci test tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_row.py`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/job-success.md` for moved-head skips emitting no result line and incrementing the counter
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run --no-sync devops ci docs`
