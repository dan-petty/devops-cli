## 1. Implementation

- [x] 1.1 Add `_collect_closed_discard_reviews` in `src/devops_cli/roadmap/watch_row.py` and invoke it in poll and scoped rounds.
- [x] 1.2 Record `review_head` in `watch.json` for closed-PR discard reviews started in `plan` mode.

## 2. Verification

- [x] 2.1 Add watch-row and review-launcher tests in `tests/roadmap/test_roadmap_watch_row.py` and `tests/roadmap/test_roadmap_review_row.py`.
- [x] 2.2 Run `pytest`, `mypy`, `ruff`, `bandit`, `devops docs check`, and `devops test fail-to-pass --base origin/main`.
