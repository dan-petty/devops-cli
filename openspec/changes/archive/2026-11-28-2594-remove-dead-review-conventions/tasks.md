# Tasks

## 1. Remove dead conventions plumbing from review code (other)

- [x] 1.1 Remove `conventions_digest`, `set_conventions`, `nearest_conventions`, `_TARGET_CONVENTIONS_CANDIDATES`, `CORPUS_CONVENTIONS_FILE`, and base conventions copying from `src/devops_cli/ai/review/profile.py`, `src/devops_cli/ai/review/review_environment.py`, `src/devops_cli/ai/review/runner.py`, `src/devops_cli/ai/review/defects.py`, and `src/devops_cli/commands/review.py`, and update `src/devops_cli/ai/tasks/review.md`.
  - Verification: `$ ! rg -n "set_conventions|conventions_digest|nearest_conventions|_TARGET_CONVENTIONS_CANDIDATES|CORPUS_CONVENTIONS_FILE" src/devops_cli/`
- [x] 1.2 Update tests in `tests/ai/review/test_review_profile.py`, `tests/ai/review/test_review_project_conventions.py`, `tests/ai/test_review_defects.py`, `tests/commands/test_review_scope.py`, and `tests/ai/client/test_batch_2_review_defects.py` to assert the removed plumbing and verify remaining behavior.
  - Verification: `$ uv run devops ci test tests/ai/review/test_review_profile.py tests/ai/review/test_review_project_conventions.py tests/ai/test_review_defects.py tests/commands/test_review_scope.py tests/ai/client/test_batch_2_review_defects.py`

## 2. Documents (documents)

- [x] 2.1 Update `docs/SELF_IMPROVEMENT.md` to remove `conventions_digest` and the per-arm conventions swap instructions, and verify with `devops ci docs`.
  - Verification: `$ uv run devops ci docs`

Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
