# Tasks

## 1. Invariant Tests and Docs Consolidation

- [x] 1.1 Write failing invariant tests for canonical PR life cycle text, links, Copilot gate removal, Phase 6 line wrapping, and skill parity
  - Verification: `$ uv run devops ci test tests/invariants/test_pr_lifecycle_docs.py`
- [x] 1.2 Move canonical PR life cycle text to `CONTRIBUTING.md`, update links in `AGENTS.md`, `docs/SDLC.md`, `docs/ROUTINE_TASKS.md`, and all three `devops-pr-ci` skill copies, remove cancelled Copilot gate prose, and break long Phase 6 lines into list items
  - Verification: `$ uv run devops ci --only docs,openspec`
