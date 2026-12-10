## 1. Guard urlsplit in Path and Claim Classifiers

Kind: behavior.

- [x] 1.1 Add failing regression tests for bracketed placeholder URLs (`https://[name]:6443/healthz`) in `tests/docs/test_docs_path_collector.py`, `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, and `tests/roadmap/refine/test_roadmap_refine_cited_paths.py`.
  Verification: `$ uv run pytest -q -n0 tests/docs/test_docs_path_collector.py tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/roadmap/refine/test_roadmap_refine_cited_paths.py`
- [x] 1.2 Add `url_scheme` in `src/devops_cli/docs/path_collector.py` and replace unguarded `urlsplit` scheme checks in `path_collector.py`, `docs_audit_claims.py`, `refine.py`, and `refine_judge.py`.
  Verification: `$ uv run pytest -q -n0 tests/docs/test_docs_path_collector.py tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/roadmap/refine/test_roadmap_refine_cited_paths.py`
