# Tasks

## 1. Behavior

- [x] 1.1 Write failing claims audit tests covering specs, README paths, accepted vs. inactive ADRs, identifier resolution, prose-only lines, and `--dry-run`
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_docs_audit.py -q`
- [x] 1.2 Implement `src/devops_cli/roadmap/steps/docs_audit_claims.py` and wire `collect_claim_groups` into `docs_audit.py`
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_docs_audit.py -q`

## 2. Documents

- [x] 2.1 Archive OpenSpec change and verify repository static checks
  - Verification: `$ make lint && uv run devops docs check`
