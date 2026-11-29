# Tasks

## 1. Implementation

- [x] 1.1 Write failing unit tests covering fingerprint marker idempotency, hash edits, miss-count close, not-planned retention, caps/soft-cap, 20-finding overflow, intake_candidate handoff, 1-search, plan mode, declared scopes, and `--dry-run`
  - Verification: `$ uv run pytest tests/roadmap/test_finding_issues.py`
- [x] 1.2 Implement `src/devops_cli/roadmap/finding_issues.py`, `IssueSearchHit` timestamps, constants, and `devops roadmap finding-issues` command
  - Verification: `$ uv run pytest tests/roadmap/test_finding_issues.py`

## 2. Docs & Validation

- [x] 2.1 Regenerate CLI docs and validate CI gates (`lint`, `format`, `typecheck`, `docs`, `openspec`, `test-tree`)
  - Verification: `$ uv run devops ci --only lint --only format --only typecheck --only docs --only openspec --only test-tree`
