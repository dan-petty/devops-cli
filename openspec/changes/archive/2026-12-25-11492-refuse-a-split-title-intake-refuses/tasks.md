# Tasks

## 1. The plan check refuses a title with no known type (behavior)

- [x] 1.1 Write the failing tests: a repair for each refused title, with no part filed before it, and a failed repair that files nothing.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py`
- [x] 1.2 Refuse a part whose title gives no `type/*` label in `_check_part_bounds`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
