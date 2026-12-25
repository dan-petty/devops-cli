# Tasks

## 1. A quoted title names an issue of a trusted account (behavior)

- [x] 1.1 Write the failing tests: each number, state and order of the copies, a renamed blocker, a false cycle, another repository and a like login, and the wait in refine, stage, implement, the task job, the tracker reads and the count of stalled items.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_dependencies.py tests/roadmap/refine/test_roadmap_refine_dependencies.py`
- [x] 1.2 Leave out the title of an account that `is_trusted` refuses in `title_dependencies`, and delete the copy of that rule in `src/devops_cli/roadmap/task_due.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_dependencies.py tests/roadmap/test_roadmap_task_row.py tests/roadmap/test_roadmap_stalled_dependency.py tests/roadmap/refine tests/roadmap/stage/test_roadmap_stage_selection.py tests/roadmap/implement/test_roadmap_implement_selection.py`

## 2. Documents

- [x] 2.1 Correct `docs/roadmap/refine.md`, `docs/roadmap/stage.md` and `docs/roadmap/task.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
