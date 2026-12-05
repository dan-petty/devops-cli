## 1. Specification & Tests

- [x] 1.1 Add failing tests in `tests/roadmap/stores/test_listing_snapshot.py` for closing, reopening, closed join, closed leave, and single-request `IncrementalListing.read`.

## 2. Implementation

- [x] 2.1 Update `merged()` in `src/devops_cli/roadmap/stores/listing_snapshot.py` to move `sub_issues_completed` alongside `sub_issues` for unchanged parents.

## 3. Verification

- [x] 3.1 Run `pytest -n 0 tests/roadmap/stores/test_listing_snapshot.py`, `ruff`, `mypy`, and `devops docs check`.
