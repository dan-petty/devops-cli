# Tasks

## 1. Behavior

- [x] 1.1 Write a failing test of the end line with 3558 requests
  - Verification: `$ uv run pytest tests/commands/test_roadmap_job_stage_end_line.py`
- [x] 1.2 Change the message `stage_job_ended`
  - Verification: `$ uv run pytest tests/commands/test_roadmap_job_stage_end_line.py`

## 2. Documents

- [x] 2.1 Check that the documents hold no old wording
  - Verification: `$ uv run devops docs check`
