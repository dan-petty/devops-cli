# Tasks

## 1. Behavior

- [x] 1.1 Write failing invariant test for session-agent data rules and review author check
  - Verification: `$ uv run pytest tests/invariants/test_agents_md.py`
- [x] 1.2 Add short data rule to `AGENTS.md` and `src/devops_cli/templates/AGENTS.md.j2` within character budget
  - Verification: `$ uv run pytest tests/invariants/test_agents_md.py`

## 2. Documents

- [x] 2.1 Add full rule to `SECURITY.md` and review author check to `docs/SDLC.md`
  - Verification: `$ uv run devops ci --check --no-cache --only docs,openspec`
