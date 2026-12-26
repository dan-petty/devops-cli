# Tasks

## 1. The trigger decides the end of an issue (behavior)

- [x] 1.1 Write the failing tests: a closed efficiency issue with each course of the daily median, an open one with no baseline, with no record of its resource, over and under the limit, a drop with and without a baseline, an edit, and a marker with no trigger.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_grade_check.py`
- [x] 1.2 Write the trigger into the marker, read the records of the 14 daily checks, and use both in the create, edit and close rules.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_grade_check.py tests/roadmap/test_job_grade_report_history.py tests/roadmap/test_signal_link.py tests/commands/test_roadmap_step_grade_check.py`

## 2. Documents

- [x] 2.1 Describe the trigger and the end of an efficiency issue in `docs/roadmap/job-success.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Mode `on` is the work of #8866.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
