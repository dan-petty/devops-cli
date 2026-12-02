# Tasks

## 1. Remove the constant-value tests

Kind: other.

- [x] 1.1 Delete the tests that only compare source content with a literal, rewrite the six mixed tests, and delete the helpers that only these tests used
  - Verification: `$ ! git grep -n -I -F -e test_slot_enums -e test_default_collection_name -e test_focal_level_enum_values -- tests`
- [x] 1.2 Run the touched test files
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_failure.py tests/github/test_repo_ref.py`

## Criteria

- Group 1: No deleted test remains and each touched test file passes.
