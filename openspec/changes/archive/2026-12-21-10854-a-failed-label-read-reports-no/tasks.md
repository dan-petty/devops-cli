# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of a 503 answer and a non-JSON answer to the read of the labels, and of an unset `prometheus.url`
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_dispatch.py`
- [x] 1.2 Keep the error of the read, and mark each `{namespaces}` fact `error`
  - Verification: `$ uv run pytest tests/roadmap/project_review`

## 2. Documents

- [x] 2.1 Update the dispatcher table, the setting description and `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops docs check`
