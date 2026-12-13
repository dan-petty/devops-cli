# Tasks

## 1. Behavior

- [x] 1.1 Write the failing test for the wait with no model call
  - Verification: `$ uv run pytest tests/roadmap/refine/test_roadmap_refine_alternatives_wait.py -n 0` fails on main with an ImportError of `alternatives_wait`
- [x] 1.2 Add `alternatives_wait` and call it at the start of `refine_one_item`
  - Verification: `$ uv run pytest tests/roadmap/refine -n 4`
- [x] 1.3 Record a check, or use a private repository, in the tests that checked other behavior
  - Verification: `$ uv run pytest tests/roadmap -n 4`

## 2. Documents

- [x] 2.1 Name the wait in the refine document
  - Verification: `$ uv run devops docs check`
