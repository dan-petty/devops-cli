# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: comment-only and layout-only changes pass; a code change, a docstring change, a new file and a file that does not parse still need a test
  - Verification: `$ uv run pytest tests/core/test_fail_to_pass.py -n 2 -k "comments_or_layout or named_head_that_changes"`
- [x] 1.2 Compare the syntax tree of each changed source file between the merge base and the head
  - Verification: `$ uv run pytest tests/core/test_fail_to_pass.py -n 2`
- [x] 1.3 List the reads in the dry run
  - Verification: `$ uv run pytest tests/core/test_fail_to_pass.py -n 2 -k dry_run`

## 2. Documents

- [x] 2.1 State the rule in `docs/TESTING.md`, `CONTRIBUTING.md`, the message and the workflow comment
  - Verification: `$ uv run devops docs check`
