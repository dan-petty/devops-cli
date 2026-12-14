# Tasks

## 1. Behavior

- [x] 1.1 Write the failing test: a review runs the pinned `openspec` and no `openspec` that the clone commits
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_openspec.py -k pinned_openspec`
- [x] 1.2 Call `isolated_openspec()` with no root in `_shown` of `src/devops_cli/roadmap/project_review/openspec_read.py`
  - Verification: `$ uv run pytest tests/roadmap/project_review/ tests/openspec/`

## 2. Documents

- [x] 2.1 Add the requirement "The OpenSpec reader runs the pinned openspec"
  - Verification: `$ uv run openspec validate --all --strict`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
