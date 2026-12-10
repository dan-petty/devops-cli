## ADDED Requirements

### Requirement: Claims and path classifiers tolerate spans rejected by urlsplit
`docs_audit_claims._looks_like_path`, `path_collector._check_path_token`, `refine._is_valid_source`, and `refine_judge._cited_proposal_names` SHALL treat any span or token that `urllib.parse.urlsplit` rejects with `ValueError` (such as `https://[name]:6443/healthz`) as having no URL scheme and SHALL continue without raising `ValueError`.

#### Scenario: Docs-audit claims check handles a bracketed placeholder URL span
- **WHEN** `run_docs_audit` scans a Markdown page containing `https://[name]:6443/healthz` alongside a missing repository path
- **THEN** the claims check completes with no `ValueError` and still reports the missing repository path
