# Tasks

## 1. A qualified reference names its issue by the number (behavior)

- [x] 1.1 Write the failing tests: a list item and a paragraph with a qualified reference and a title, with and without an issue of this repository that has the title, and a full refine round of each.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_dependencies.py tests/roadmap/refine/test_roadmap_refine_blocked.py`
- [x] 1.2 Use `_is_reference` in `_quoted_titles`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine tests/roadmap/test_roadmap_dependencies.py tests/roadmap/test_roadmap_markdown.py`

## 2. Documents

- [x] 2.1 Say in `docs/roadmap/refine.md` which list items name no issue by a title.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
