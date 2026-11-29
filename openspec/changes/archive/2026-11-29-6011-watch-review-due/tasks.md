# Tasks

## 1. Behavior

- [x] 1.1 Add failing unit and watch-round tests for `review_due` and `WatchRoundResult.review_due` in `tests/roadmap/steps/test_roadmap_due_steps.py` and `tests/roadmap/test_roadmap_watch_row.py`
  - Verification: `pytest tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py`
- [x] 1.2 Implement `WatchState.review_head`, `WatchState.fix_checks_result`, `review_due`, and `WatchRoundResult.review_due` in `src/devops_cli/roadmap/steps/watch.py` and `src/devops_cli/roadmap/watch_row.py`
  - Verification: `pytest tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_roadmap_watch_scoped.py`

## 2. Documents

- [x] 2.1 Document `review_due` in `docs/CLUSTER.md`
  - Verification: `uv run --no-sync devops ci --only lint,format,typecheck,docs,openspec,constructs,test-tree,startup-imports`
