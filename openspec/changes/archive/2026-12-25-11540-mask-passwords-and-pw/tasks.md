# Tasks

## 1. The words and the list (behavior)

- [x] 1.1 Write the tests of `passwords`, `pw` and the items of a list in `tests/security/`
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`
- [x] 1.2 Add the words and the rule for a list to `src/devops_cli/security/sanitizer.py`
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py`

## 2. Documents

- [x] 2.1 State the rules in the spec `secret-masking`
  - Verification: `$ uv run devops openspec validate --all --strict`
