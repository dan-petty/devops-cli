# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: a runner stop counts `stopped`, an eviction counts `evicted`, an unschedulable Workflow gets the class `unschedulable`
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_submit.py tests/roadmap/implement/test_roadmap_implement_deadline.py`
- [x] 1.2 Derive the result in `_outcome`, mark the Workflow in `_stall`, add the class
  - Verification: `$ uv run pytest tests/roadmap/implement`

## 2. Documents

- [x] 2.1 Spec delta, `docs/TELEMETRY.md`, `docs/ROADMAP_WORKFLOW.md` and the catalog query
  - Verification: `$ uv run devops openspec validate 10639-implement-job-counting`
