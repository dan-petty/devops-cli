## Context

Python's `urllib.parse.urlsplit` validates bracketed netlocs as IPv4/IPv6 literals and raises `ValueError` for documentation placeholders such as `https://[name]:6443/healthz`. Four Markdown/token classifiers (`path_collector._check_path_token`, `docs_audit_claims._looks_like_path`, `refine._is_valid_source`, and `refine_judge._cited_proposal_names`) call `urlsplit` directly on unvalidated spans.

## Decisions

- **Single shared helper `url_scheme(token)` in `devops_cli.docs.path_collector`**: Centralizes the narrow `except ValueError: return ""` guard in the module already imported by `docs_audit_claims` and `refine`.
- **Skip `://` entries in `_cited_proposal_names`**: Prevents malformed URL placeholders from being forwarded to the refine judge as repository file names.

## Alternatives Rejected

- **Duplicating `try/except ValueError` inline in four modules**: Rejected in favor of one tested helper `url_scheme` in `path_collector.py`.
- **Broad `except Exception`**: Rejected because only `ValueError` is raised by `urlsplit` for invalid bracketed netlocs.
