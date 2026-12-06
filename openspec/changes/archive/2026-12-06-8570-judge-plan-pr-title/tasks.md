# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for stage-plan title classification when `stage.pr` is unset and for keeping `implement.pr` unset on stage-plan pulls during `prepare_implement`, `RunReport.stop`, and `RunReport.end_drafted`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_draft_readiness.py tests/roadmap/implement/test_roadmap_implement_phases.py`
- [x] 1.2 Update `kind_of`, add `is_stage_plan_pull`, and guard `prepare_implement`, `RunReport.stop`, and `RunReport.end_drafted`.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_draft_readiness.py tests/roadmap/implement/ tests/roadmap/test_roadmap_phase.py tests/roadmap/test_roadmap_inbox.py`

## 2. Documents

- [x] 2.1 Update `kind_of` docstring and `pr-merge-readiness` OpenSpec requirements, then run lint and OpenSpec validation.
  - Verification: `$ make lint && uv run devops openspec validate --all --strict`
