# Tasks

## 1. One set of masking rules

- [x] 1.1 Write the tests of the credential names, the JSON texts, the service formats and the values that stay in `tests/security/test_secret_redaction.py`, and the properties in `tests/security/test_redaction_properties.py`, and see them fail
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`
- [x] 1.2 Add the rule for names, the service formats and Basic authentication to `src/devops_cli/security/sanitizer.py`
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py tests/review/test_review_syntax_masking.py`
- [x] 1.3 Remove the second list from `src/devops_cli/ai/diff/difftastic.py`, and compare the diff and the text in `tests/ai/diff/test_difftastic.py`
  - Verification: `$ uv run pytest -n 4 tests/ai/diff/test_difftastic.py`
- [x] 1.4 Take the list of code languages of `src/devops_cli/ai/analyze/scanner.py` from the masker, and class a shell script as data
  - Verification: `$ uv run pytest -n 4 tests/review/test_review_syntax_masking.py`
- [x] 1.5 Rename the key `registry_token` of `devops roadmap registries` to `text` in `src/devops_cli/commands/roadmap_items.py`
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_registries.py`
