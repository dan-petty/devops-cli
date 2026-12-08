# Tasks

## 1. Behavior

- [x] 1.1 Add `test_an_open_issue_that_quotes_the_marker_stays_open_and_unedited` to `tests/github/onboard/test_service_onboard.py`. It fails on the base
  - Verification: `$ uv run pytest -n 0 tests/github/onboard/test_service_onboard.py -k quotes_the_marker`
- [x] 1.2 Add `starts_with_onboard_marker` and use it in `is_onboarding_issue` and `_find_open_onboarding_issue`
  - Verification: `$ uv run pytest -n 4 tests/github/onboard tests/roadmap/stores`
