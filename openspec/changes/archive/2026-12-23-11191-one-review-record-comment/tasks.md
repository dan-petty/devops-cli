# Tasks

## 1. One comment for each head (behavior)

- [x] 1.1 Add failing tests for a shared comment, the time of each record, a changed verdict, a second login and writers at the same time
  - Verification: `$ uv run pytest -n 4 tests/github/test_review_records.py`
- [x] 1.2 Key the comment by head, merge the records and hold the lock in `src/devops_cli/github/review_records.py`
  - Verification: `$ uv run pytest -n 4 tests/github/test_review_records.py tests/commands/test_pr_review_record.py tests/github/test_merge_check_lenses.py tests/github/test_merge_readiness.py`

## 2. Documents (documentation)

- [x] 2.1 State in the skill `devops-pr-review` that each lens writes into one comment
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
