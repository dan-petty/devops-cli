# Tasks

## 1. Behavior

- [x] 1.1 In `tests/roadmap/refine/test_roadmap_refine_gateway_failures.py`, `test_a_proposal_that_never_fits_the_schema_skips_only_its_item` asserts that the warning names `leaked_model_key (extra_forbidden)` and holds no reply text. It fails on the base
  - Verification: `$ uv run pytest -n 0 tests/roadmap/refine/test_roadmap_refine_gateway_failures.py -k never_fits`
- [x] 1.2 Move `violation_summary` to `src/devops_cli/roadmap/failure.py`, add `first_violations`, and add its text to the warning of `_failed_item`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine tests/roadmap/stage`
