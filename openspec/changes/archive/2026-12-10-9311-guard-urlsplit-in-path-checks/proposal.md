# Proposal: #9311

## Why

Unguarded `urllib.parse.urlsplit` calls on arbitrary Markdown code spans and proposal tokens crash with `ValueError: 'name' does not appear to be an IPv4 or IPv6 address` whenever a span contains a bracketed placeholder host such as `https://[name]:6443/healthz` (#9311). The same unguarded call in `path_collector._check_path_token` also crashes live `roadmap-service` `refine` rounds on `dan-petty/devops-cli` (triggering `RoadmapServiceRoundsPage6h`).

## What Changes

This change alters observable behavior of `docs-audit` claims collection and `refine` path validation and therefore carries a spec delta under `roadmap-docs-audit`:

- Add `url_scheme(token)` in `src/devops_cli/docs/path_collector.py` that returns `urlsplit(token).scheme` and returns `""` when `urlsplit` raises `ValueError`.
- Use `url_scheme` in `path_collector._check_path_token`, `docs_audit_claims._looks_like_path`, `refine._is_valid_source`, and `refine_judge._cited_proposal_names` (skipping malformed `://` entries in `_cited_proposal_names`).
- Add regression unit tests covering `https://[name]:6443/healthz` across `tests/docs/test_docs_path_collector.py`, `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, and `tests/roadmap/refine/test_roadmap_refine_cited_paths.py`.

This change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-docs-audit`: treats code spans rejected by `urllib.parse.urlsplit` (such as `https://[name]:6443/healthz`) as non-URLs without raising `ValueError`.

## Impact

- `src/devops_cli/docs/path_collector.py`
- `src/devops_cli/roadmap/steps/docs_audit_claims.py`
- `src/devops_cli/roadmap/refine/refine.py`
- `src/devops_cli/roadmap/refine/refine_judge.py`
- `tests/docs/test_docs_path_collector.py`, `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, `tests/roadmap/refine/test_roadmap_refine_cited_paths.py`

## Feasibility

Confirmed against live `roadmap-service` logs (crashing in `path_collector.py:280` with `ValueError: 'name' does not appear to be an IPv4 or IPv6 address`) and the `#9311` reproduction (`docs_audit_claims.py:172`), plus matching unguarded calls in `refine.py:2019` and `refine_judge.py:107`.

## Existing Tool Considered

Python stdlib `urllib.parse.urlsplit` wrapped with a narrow `except ValueError:` guard covers the requirement with no extra dependency. No internal code is deleted.
