# Tasks

## 1. Behavior

- [x] 1.1 Add regression test for head change with identical verdict, lens, and commands in `tests/github/test_review_records.py`
  - Verification: `pytest -n 0 tests/github/test_review_records.py -q` (failed before fix with `(True, False, False)`)
- [x] 1.2 Set `allow_repeat=True` on `JobComment` in `record_pr_review`
  - Verification: `pytest -n 0 tests/github/test_review_records.py -q`

## 2. Checks

- [x] 2.1 Run `ruff`, `mypy`, and archive OpenSpec change
  - Verification: `ruff check` and `mypy` pass and `devops openspec archive 11028-review-record-allow-repeat --yes` succeeds
