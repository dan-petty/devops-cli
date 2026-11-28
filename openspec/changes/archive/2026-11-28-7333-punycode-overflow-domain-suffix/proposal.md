# Proposal: #7333

## Why

A long punycode label such as `xn--11111111111111111111a` raises `OverflowError` inside CPython 3.14.10's `punycode` codec when `tldextract` decodes it. Because callers (`is_example_or_invalid_domain`, `is_local_or_reserved_domain`, `classify_network_target`, `is_public_dns_name`, and `web_search`) do not catch `OverflowError`, `web_search` and host classification crash.

## What Changes

- Add `extract_tld(host)` in `src/devops_cli/core/dns_names.py` catching `OverflowError` and returning `None`.
- Use `extract_tld` in `is_public_dns_name` (`src/devops_cli/core/dns_names.py`) and a shared `_domain_suffix` helper in `src/devops_cli/security/reference_extractor.py`.
- Add regression tests in `tests/security/test_reference_name_classes.py`, `tests/ai/test_web_search.py`, and `tests/core/test_validation.py`.

## Capabilities

- `web-search`: Ensure queries containing an un-decodable punycode label pass the search guard without `OverflowError`.

## Impact

- Modified files: `src/devops_cli/core/dns_names.py`, `src/devops_cli/security/reference_extractor.py`, `tests/security/test_reference_name_classes.py`, `tests/ai/test_web_search.py`, `tests/core/test_validation.py`.
- Pending a person after merge: file the upstream `OverflowError` report and link it on #7333.

## Feasibility

Reproduced locally in Python 3.14.10 (`tldextract` 5.4.0, `idna` 3.20): both `is_local_or_reserved_domain('xn--' + '1' * 20 + 'a')` and `is_public_dns_name('xn--' + '1' * 20 + 'a')` raise `OverflowError: Python int too large to convert to C ssize_t`.

## Existing Tool Considered

None. The alternatives check of `2026-11-26` in #7333 recorded verdict `none`: `tldextract` and `idna` still propagate the arithmetic overflow, so one narrow `OverflowError` guard in the shared extractor helper (~3,000 tokens, ~2 hours) avoids adding a dependency.
