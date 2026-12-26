# Tasks

## 1. The end of a value

- [x] 1.1 Write the tests of the end of a value and of a bearer token in `tests/security/test_secret_redaction.py`
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`
- [x] 1.2 Use one end of a value in the rules of `src/devops_cli/security/sanitizer.py`
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py`

## 2. Documents

- [x] 2.1 State the rule in the spec `secret-masking`
  - Verification: `$ uv run devops openspec validate --all --strict`
