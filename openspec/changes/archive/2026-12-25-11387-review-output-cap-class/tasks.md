# Tasks

## 1. Write the class of the error

- [x] 1.1 Write a test for the run in one step and a test for the run in phases. Each has a cut reply, a spent provider key and a provider error. See the first two cases fail with `class=provider`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review.py tests/roadmap/steps/test_roadmap_review_phases.py -k class`
- [x] 1.2 Take the class of a failed model call from `failure_class_of` in `_judge` and in `agent_phase`, and carry it in the field `failure_class` of `ReviewVerdictFile` to `publish_phase`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_review.py tests/roadmap/steps/test_roadmap_review_phases.py`

## Workflow follow-up

- Pending an agent: after the release, read the review result lines of 24 hours in Loki with `{namespace="devops"} |= "roadmap job result: job=review " |= "class=output_cap"`, and post whether each line has `infra=false`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
