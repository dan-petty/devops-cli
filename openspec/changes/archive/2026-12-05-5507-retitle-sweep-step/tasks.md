# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for deterministic retitle sweep step, intake title-fault rewrites, status-lane row placement, and docs consistency
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_retitle.py tests/roadmap/intake/test_roadmap_intake_retitle_fault.py`
- [x] 1.2 Implement `src/devops_cli/roadmap/steps/retitle.py`, `devops roadmap step retitle`, telemetry instruments, and `RetitleRecordKey.FAULT` / `CHECKED`
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_retitle.py`
- [x] 1.3 Move `retitle` row from `MODEL_ROWS` to `NO_MODEL_ROWS`, remove `devops roadmap retitle`, `ai.tasks.retitle`, and `DEFAULT_ROADMAP_RETITLE_INTERVAL_MINUTES`, and wire intake title rewrites
  - Verification: `$ uv run pytest tests/roadmap/intake/test_roadmap_intake_retitle_fault.py tests/roadmap/test_roadmap_retitle*.py`

## 2. Documents

- [x] 2.1 Update roadmap docs (`jobs.md`, `intake.md`, `job-success.md`, `refine.md`, `implement.md`, `CLUSTER.md`, `CONTRIBUTING.md`) and regenerate generated docs
  - Verification: `$ uv run devops docs check`
