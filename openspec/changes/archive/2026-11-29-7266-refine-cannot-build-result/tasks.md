# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for person-question precedence, cannot-build reply/wait, `cannot_build` result line, and failed `acceptance_criteria` stop reason and criterion count.
  - Verification: `uv run pytest tests/roadmap/refine/test_roadmap_refine_job_failure.py tests/roadmap/refine/test_roadmap_refine_job_result.py -q`
- [x] 1.2 Implement `CannotBuild`, `RefineReply`, `RefineRecordKey.CANNOT_BUILD`, person-question precedence in `form_checks`/`_job_failure`, and `stop_reason`/`acceptance_criteria` logging in `refine.py`, `job_result.py`, `store.py`, `repair.py`, and `messages.py`.
  - Verification: `uv run pytest tests/roadmap/refine/ -n auto -q`

## 2. Documents

- [x] 2.1 Update refine prompts and `docs/roadmap/refine.md`.
  - Verification: `uv run devops ci --only docs,openspec`
