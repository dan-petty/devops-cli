# Tasks

## 1. The writers and the gates take the toolchain preset

- [x] 1.1 Write the failing tests of the documents task, the form check, the stage job, the scaffold, the rewrite, the amendment and the split
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_task_verification.py tests/roadmap/stage/test_roadmap_stage_form.py`
- [x] 1.2 Pass the preset of the default branch to each writer and gate of a plan
  - Verification: `$ uv run devops ci test tests/roadmap`
- [x] 1.3 Give the command of the preset to the two stage prompts, and replay the stage cases before and after the change
  - Verification: `$ uv run devops roadmap eval stage --replay`

## 2. Documents

- [x] 2.1 Describe the rule in `docs/roadmap/stage.md`, `docs/roadmap/plan-check.md`, `docs/roadmap/plan-recheck.md` and `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops ci docs`

## Workflow follow-up

- A person reviews the diff.
