# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for overflowing punycode labels in `tests/security/test_reference_name_classes.py`, `tests/ai/test_web_search.py`, and `tests/core/test_validation.py`
  - Verification: `$ uv run pytest tests/security/test_reference_name_classes.py tests/ai/test_web_search.py tests/core/test_validation.py -q`
- [x] 1.2 Add `extract_tld` in `src/devops_cli/core/dns_names.py` and `_domain_suffix` in `src/devops_cli/security/reference_extractor.py`
  - Verification: `$ uv run devops ci test tests/security/test_reference_name_classes.py tests/ai/test_web_search.py tests/core/test_validation.py`

## 2. Documents

- [x] 2.1 Add OpenSpec `web-search` scenario for long punycode labels
  - Verification: `$ uv run devops openspec check`
