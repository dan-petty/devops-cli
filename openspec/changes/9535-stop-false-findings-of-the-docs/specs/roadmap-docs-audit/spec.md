# Spec Delta

## MODIFIED Requirements

### Requirement: Claims and path classifiers tolerate spans rejected by urlsplit
`path_collector.missing_path_for_span` (the path check of the claims module), `path_collector._check_path_token`, `refine._is_valid_source`, and `refine_judge._cited_proposal_names` SHALL raise no `ValueError` for a span or token that `urllib.parse.urlsplit` rejects (such as `https://[name]:6443/healthz`).

#### Scenario: Docs-audit claims check handles a bracketed placeholder URL span
- **WHEN** `run_docs_audit` scans a Markdown page containing `https://[name]:6443/healthz` alongside a missing repository path
- **THEN** the claims check completes with no `ValueError` and still reports the missing repository path
