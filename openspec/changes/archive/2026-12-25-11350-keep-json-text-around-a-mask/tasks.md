# Tasks

## 1. The end of a URL

- [x] 1.1 Write the tests of a URL in a JSON list and of a quote mark in a password in `tests/security/test_secret_redaction.py`
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`
- [x] 1.2 End a URL at the end of its string in `_mask_url_candidate`, in `src/devops_cli/security/sanitizer.py`
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py tests/ai/client/test_url_credential_masking.py`

## 2. Documents

- [x] 2.1 State the end of a URL in the spec `secret-masking`
  - Verification: `$ uv run devops openspec validate --all --strict`
