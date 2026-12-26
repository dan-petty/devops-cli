# Tasks

## 1. The value after a cut value (behavior)

- [x] 1.1 Write the tests of the four texts, of a cut value with more words and of a whole JSON value in `tests/security/test_secret_redaction.py`
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`
- [x] 1.2 Use the check for each name in `src/devops_cli/security/sanitizer.py`
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py`

## 2. Documents

- [x] 2.1 State the rule in the spec `secret-masking`
  - Verification: `$ uv run devops openspec validate --all --strict`
