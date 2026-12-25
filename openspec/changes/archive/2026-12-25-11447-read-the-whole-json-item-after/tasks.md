# Tasks

## 1. The end of a JSON key

- [x] 1.1 Write the tests of a value with a colon at its start and of a JSON key with a separator at its end in `tests/security/test_secret_redaction.py`
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`
- [x] 1.2 Read the whole JSON item after the mark in `_NAMED_VALUE_RE` of `src/devops_cli/security/sanitizer.py`
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py`

## 2. Documents

- [x] 2.1 State the rule in the spec `secret-masking`
  - Verification: `$ uv run devops openspec validate --all --strict`
