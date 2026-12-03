# Tasks

## 1. Behavior

- [x] 1.1 Add the failing tests of the session line: completed, partial, failed, pull request item, summary and the first-pass counts
  - Verification: `$ uv run devops ci test tests/ai/review/test_review_session_result_line.py tests/roadmap/test_job_result.py`
- [x] 1.2 Add the job `code_review`, its result enum, its success set and its first-pass rule, and write the line from `execute_review_workflow`
  - Verification: `$ uv run devops ci test tests/ai/review/test_review_session_result_line.py tests/roadmap/test_job_result.py tests/roadmap/test_job_grade_code_review.py`

## 2. Documents

- [x] 2.1 List the job in `docs/roadmap/job-success.md`
  - Verification: `$ uv run devops docs generate --check`

## Workflow follow-up

- An agent runs the live proof after the release: a session on an open bot pull request, with its result line in a comment on #5170.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
