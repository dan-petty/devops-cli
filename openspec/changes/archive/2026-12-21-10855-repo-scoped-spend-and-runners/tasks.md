# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the label placeholders, the refusal of `{name_slug}`, the runner joins, the gateway spend of the repository and the `of all repositories` marker
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_catalog.py tests/roadmap/project_review/test_review_presentation.py -p no:randomly`
- [x] 1.2 Scope the runner facts and the gateway spend, and mark the facts of all repositories
  - Verification: `$ uv run pytest tests/roadmap tests/commands/test_roadmap_review.py tests/github -p no:randomly`

## 2. Documents

- [x] 2.1 Update the catalog header, the catalog module text, the schema, the `RepoRef.name_slug` text and `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops docs check`
