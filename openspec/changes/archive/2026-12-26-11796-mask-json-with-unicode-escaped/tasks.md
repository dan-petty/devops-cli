# Tasks

## 1. Change the mask

- [x] 1.1 Add `test_nested_json_with_unicode_quote_marks_is_masked` for depths 0 through 4, with one writer and with two writers.
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py -k nested_json`
- [x] 1.2 Start the pass on a text with `\u0022` in `_has_deep_quote_mark`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py -k nested_json`
