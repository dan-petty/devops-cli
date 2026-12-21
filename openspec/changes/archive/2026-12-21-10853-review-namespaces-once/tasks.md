# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: one label read before the first fact, the loader refusal of a fixed namespace, the shipped-catalog guard and the SRE capacity scope
  - Verification: `$ uv run pytest tests/roadmap/project_review -p no:randomly`
- [x] 1.2 Resolve the namespaces once, and scope the catalog facts and the SRE capacity
  - Verification: `$ uv run pytest tests/roadmap/project_review tests/commands/test_roadmap_review.py`

## 2. Documents

- [x] 2.1 Update the catalog header, the setting description and `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops docs check`
