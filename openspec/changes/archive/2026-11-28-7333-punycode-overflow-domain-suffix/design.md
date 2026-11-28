# Design

## Decisions

- Wrap `get_tld_extractor()(host)` in a single shared helper `extract_tld(host)` in `src/devops_cli/core/dns_names.py` that catches `OverflowError` and returns `None`, so all PSL lookups (`is_public_dns_name`, `is_example_or_invalid_domain`, and `is_local_or_reserved_domain` via `_domain_suffix`) treat punycode overflow labels uniformly as having no public suffix.
- Catch `OverflowError` only, keeping decode errors (`UnicodeError`) handled inside `tldextract`/`idna` and avoiding any broad `Exception` catch.

## Rejected alternatives

- Catch `OverflowError` only inside `web_search._guard`: leaves `classify_network_target`, `is_local_or_reserved_domain`, `is_example_or_invalid_domain`, and `is_public_dns_name` crashing for direct callers.
- Treat overflowing labels as local domains: blocks legitimate queries containing arbitrary malformed `xn--` tokens from web search.
