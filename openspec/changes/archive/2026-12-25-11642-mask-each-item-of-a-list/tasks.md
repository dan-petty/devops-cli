# Tasks

## 1. The list and the second name (behavior)

- [x] 1.1 Write the tests of the three forms and of the two lines that stay in `tests/security/test_secret_redaction.py`
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`
- [x] 1.2 Change the rules in `src/devops_cli/security/sanitizer.py`
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py`

## 2. Documents

- [x] 2.1 State the rules in the spec `secret-masking`
  - Verification: `$ uv run devops openspec validate --all --strict`
