# Tasks

## 1. The tests

Kind: other.

- [x] 1.1 Delete the 76 tests, and the two test files that then hold no test
  - Verification: `$ ! git grep -n -e test_image_pins_tests_hold_no_digest_literal -e test_removed_retitle_messages_are_absent_from_catalog -e test_a_removed_limit_does_not_come_back -- tests/`
- [x] 1.2 Trim the 49 tests to the check of the behavior
  - Verification: `$ uv run pytest -n 2 tests/github/test_service_app_grant.py tests/k8s/test_loki_url_setting.py tests/roadmap/test_roadmap_brain_daily.py tests/roadmap/test_roadmap_outcome_fit.py`
- [x] 1.3 Remove the constants, the functions and the imports that only these tests used
  - Verification: `$ uv run ruff check tests`

## 2. The specs

Kind: other.

- [x] 2.1 Remove or correct each requirement and each scenario that asked for a deleted check
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## 3. The checks

Kind: other.

- [x] 3.1 Run the whole suite, and compare the coverage with `main`
  - Verification: `$ make test`

## Workflow follow-up

- None.
