# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the SRE timeline query, the skip with a reason, the run and the dry run
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_sre.py tests/commands/test_roadmap_review.py`
- [x] 1.2 Give the namespaces of the review to the SRE section and to the dry run
  - Verification: `$ uv run pytest tests/roadmap/project_review tests/commands/test_roadmap_review.py`

## 2. Documents

- [x] 2.1 Update the setting description and `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops docs check`
