## 1. Documentation update (documents)
- [x] 1.1 Update `docs/SDLC.md` with `#### Machine Merges`, current Renovate preset rule, and updated merge rules.
  Verification: `$ uv run devops docs check`
- [x] 1.2 Link `AGENTS.md` rule to `docs/SDLC.md#machine-merges` while preserving all safety exceptions and character budget.
  Verification: `$ uv run pytest tests/invariants/test_agents_md.py`
