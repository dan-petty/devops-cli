# Tasks

## 1. Protocol guard and command check

- [x] 1.1 Add failing tests in `tests/ai/review/test_docs_review_loop.py` for the group-analysis arm protocol, thresholds, shared `DEVOPS_CLI_CONFIG` pinning, negative-control missing phrase detection, and `devops ai runs` command parsing
  - Verification: `$ uv run devops ci test tests/ai/review/test_docs_review_loop.py`

## 2. Protocol documentation

- [x] 2.1 Add `#### Group-analysis arm comparison (#4831)` under `### Prompt Benchmarking` in `docs/SELF_IMPROVEMENT.md`
  - Verification: `$ uv run devops ci test tests/ai/review/test_docs_review_loop.py && uv run devops ci docs`
