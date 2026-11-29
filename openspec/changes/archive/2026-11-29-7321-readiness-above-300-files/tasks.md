# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/github/test_merge_readiness.py` and `tests/commands/test_pr.py` for 503-file compare completion, unreadable local diff, and git status mapping
  - Verification: `$ uv run devops ci fail-to-pass --base origin/main`
- [x] 1.2 Implement `complete_compare_files` and wire it into `read_changed_files` and `read_draft`
  - Verification: `$ uv run pytest tests/github/test_merge_readiness.py tests/commands/test_pr.py -q`

## 2. Documents

- [x] 2.1 Update `pr-merge-readiness` specification delta and pass OpenSpec and CI checks
  - Verification: `$ uv run devops openspec check`
