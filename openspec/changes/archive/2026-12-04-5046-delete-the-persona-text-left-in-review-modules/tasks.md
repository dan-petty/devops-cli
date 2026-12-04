# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/review/test_no_persona_leftovers.py` verifying removal of unused `personas` parameter, dead rendering helpers, `SkipJsonSchema`, stale comments/docstrings, `"Persona:"` UI label, and `--all` hint
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/review/test_no_persona_leftovers.py`
- [x] 1.2 Remove unused `personas` parameter, `SkipJsonSchema` annotations, dead rendering helpers, stale comments/docstrings, `"Persona"` UI labels, and `--all` hint across review, schema, output, and command modules, and update affected tests
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/review/ tests/ai/review/ tests/commands/test_review*.py tests/models/ tests/output/`

## 2. Documents

- [x] 2.1 Rewrite present-tense multi-persona review prose in `docs/SELF_IMPROVEMENT.md` in ASD-STE100 while preserving calibration records, A/B protocols, interactive chat personas, and `#4831`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci --check --only format,lint,typecheck,docs`
