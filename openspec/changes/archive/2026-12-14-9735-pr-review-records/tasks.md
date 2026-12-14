# Tasks: #9735

## Implementation

- [x] 1.1 Register `CommentJob.PR_REVIEW_RECORD` and its markers in `comment_registry.py` and `constants.py`.
- [x] 1.2 Implement `src/devops_cli/github/review_records.py` (models, formatter, parser, writer, reader, dry-run plans).
- [x] 1.3 Add `devops pr review-record` and `devops pr review-records` to `src/devops_cli/commands/pr.py` and help strings to `src/devops_cli/lang/en/help.py`.

## Verification

- [x] 2.1 Add offline tests in `tests/github/test_review_records.py` and `tests/commands/test_pr_review_record.py`, regenerate PR command docs, and run tests and linters.
