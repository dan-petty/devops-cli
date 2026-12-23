# Tasks

## 1. The two reviews

- [x] 1.1 Add the tests of two reviewers, two COMMENT reviews, one defect and one missing reply, which fail on the base, and ask the two reviewers in the step and its phases
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_review.py tests/roadmap/steps/test_roadmap_review_phases.py -q`
- [x] 1.2 Give each reviewer its own prompt and its own task
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_review_judge.py -q`

## 2. The gate and the fix rounds

- [x] 2.1 Add the tests of the review of a draft, the gate, the fix unit and the stop, and change the watch row
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_review_state.py tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/test_roadmap_watch_row.py -q`
- [x] 2.2 Add the tests of a fix round for the findings, and change the step `fix-checks`
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_fix_checks.py -q`

## 3. Configuration and documents

- [x] 3.1 Set `roadmap.review.mode` to `on` in the ConfigMap and its sandbox copy
  - Verification: `$ uv run pytest tests/k8s/test_k8s_configmap.py -q`
- [x] 3.2 Write the reviews, the gate and the fix rounds in the documents
  - Verification: `$ uv run devops docs check`
