# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the resourceVersion query in namespace `devops`, no row in other reviews, the dry-run plan and the namespaces of `run_review`
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_self_improvement_config_changes.py tests/roadmap/project_review/test_review_facts.py -p no:randomly`
- [x] 1.2 Read the resourceVersion in the namespaces of the review
  - Verification: `$ uv run pytest tests/roadmap tests/commands/test_roadmap_review.py -p no:randomly`

## 2. Documents

- [x] 2.1 Update `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops docs check`
